from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
import logging
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from safe_mind.api.app_auth import router as app_auth_router
from safe_mind.api.health import router as health_router
from safe_mind.api.ingestion import router as ingestion_router
from safe_mind.api.metrics import router as metrics_router
from safe_mind.api.next_integration import router as next_integration_router
from safe_mind.core.config import settings, validate_production_settings
from safe_mind.core.metrics import metrics
from safe_mind.storage.factory import get_signal_store

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    del app
    validate_production_settings()
    get_signal_store().initialize()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title=settings.api_title, lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        path = request.url.path
        if path == "/v1/app/messages":
            request.state.ingest_failure = "invalid_payload"
        if path in {
            "/v1/app/messages", "/v1/app/ping", "/v1/auth/start", "/v1/auth/verify",
            "/v1/ingest/messages",
            "/v1/integrations/next/messages",
        } or path.startswith(("/eval/conversations/simulations", "/eval/app-access", "/admin/api")):
            return JSONResponse(
                status_code=422,
                content={"detail": [
                    {key: error[key] for key in ("loc", "type", "msg")}
                    for error in exc.errors()
                ]},
            )
        return await request_validation_exception_handler(request, exc)

    @app.middleware("http")
    async def record_http_metrics(request: Request, call_next):
        started_at = perf_counter()
        response = await call_next(request)
        if request.method == "POST" and request.url.path == "/v1/app/messages" and response.status_code in (401, 403, 422, 429):
            code = getattr(request.state, "ingest_failure", None) or {
                401: "invalid_auth", 403: "access_or_device_denied", 422: "invalid_payload", 429: "daily_conversation_limit",
            }[response.status_code]
            metrics.increment(f"conversation.ingest.{code}")
            logger.warning("Conversation ingestion rejected: %s (HTTP %d)", code, response.status_code)
        if request.url.path.startswith(("/admin/api", "/eval/")):
            response.headers["Cache-Control"] = "no-store"
        elapsed_ms = (perf_counter() - started_at) * 1000
        route = getattr(request.scope.get("route"), "path", request.url.path)
        method = request.method
        status_family = f"{response.status_code // 100}xx"
        metrics.increment("http.requests.total")
        metrics.increment(f"http.requests.{method}.{route}.{status_family}")
        metrics.observe_ms("http.request.duration", elapsed_ms)
        return response

    app.include_router(health_router)
    app.include_router(metrics_router)
    app.include_router(app_auth_router)
    app.include_router(ingestion_router)
    app.include_router(next_integration_router)
    if settings.enable_eval_ui:
        from safe_mind.api.eval_ui import router as eval_ui_router

        if settings.signal_store_provider == "mongodb":
            from safe_mind.api.team_admin import api, pages
            from safe_mind.api.team_session import router as session_router

            app.include_router(pages)
            app.include_router(session_router)
            app.include_router(api)
        app.include_router(eval_ui_router)
    return app


app = create_app()
