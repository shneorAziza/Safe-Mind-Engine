from __future__ import annotations

import csv
import json
import os
import secrets
from threading import Thread
from io import StringIO
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Callable, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field, model_validator

from safe_mind.alerts.finalization import finalize_alert_day
from safe_mind.alerts.engine import build_alert_timeline
from safe_mind.alerts.models import AlertTimelineDay, ParentAlertDecision
from safe_mind.api.app_access import router as app_access_router
from safe_mind.api.eval_conversations import router as conversation_router
from safe_mind.api.eval_ui_react import EVAL_HTML as REACT_EVAL_HTML
from safe_mind.api.team_session import COOKIE, require_team
from safe_mind.core.config import settings
from safe_mind.integrations.parent_contacts import ParentContact
from safe_mind.integrations.whatsapp import WhatsAppSendResult, send_parent_whatsapp_alert
from safe_mind.pipeline import process_message
from safe_mind.schemas.ingestion import IngestMessageRequest
from safe_mind.storage.factory import SignalStore, get_signal_store
from safe_mind.storage.models import StoredSignal

security = HTTPBasic(auto_error=False)


def require_eval_auth(
    request: Request, credentials: HTTPBasicCredentials | None = Depends(security),
) -> None:
    if COOKIE in request.cookies:
        require_team(request)
        return
    password = settings.eval_auth_password
    if not password:
        if _eval_auth_password_required():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Eval auth password is not configured.",
            )
        return

    if credentials is None:
        raise _auth_error()

    username_ok = secrets.compare_digest(credentials.username, settings.eval_auth_username)
    password_ok = secrets.compare_digest(credentials.password, password)
    if not username_ok or not password_ok:
        raise _auth_error()


def _eval_auth_password_required() -> bool:
    return settings.env.lower() == "production" or settings.signal_store_provider == "mongodb"


def _auth_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Eval authentication required.",
        headers={"WWW-Authenticate": "Basic"},
    )


router = APIRouter(tags=["eval-ui"], dependencies=[Depends(require_eval_auth)])
router.include_router(conversation_router)
router.include_router(app_access_router)


class EvalRuntimeInfo(BaseModel):
    psychological_analyzer_provider: str
    psychological_analyzer_model: str | None = None
    embedding_provider: str | None = None
    embedding_model: str | None = None
    strict_model_eval: bool = True


class EvalRunRequest(BaseModel):
    messages: list[str] = Field(min_length=1)
    persist: bool = False
    create_vector: bool = False
    source_app: str = "eval-ui"
    locale: str | None = "he"
    child_user_id: UUID | None = None
    start_day: date | None = None
    one_message_per_day: bool = False


class EvalRunResponse(BaseModel):
    count: int
    child_user_id: UUID
    runtime: EvalRuntimeInfo
    results: list[dict]


class EvalDatasetMessage(BaseModel):
    timestamp: datetime
    message: str = Field(min_length=1, max_length=10000)
    source_app: str | None = None
    locale: str | None = None


class EvalDatasetFinalizedDay(BaseModel):
    day: date
    decision: ParentAlertDecision | None = None
    alert_delivery: Literal["not_needed", "dry_run", "sent", "skipped", "failed"] = "not_needed"
    whatsapp_result: WhatsAppSendResult | None = None


class EvalDatasetRunRequest(BaseModel):
    dataset_text: str | None = Field(default=None, max_length=2_000_000)
    dataset_format: Literal["csv", "json"] = "csv"
    messages: list[EvalDatasetMessage] | None = None
    child_user_id: UUID | None = None
    uid: str | None = Field(default=None, max_length=200)
    device_id: UUID | None = None
    parent_phone: str | None = Field(default=None, max_length=40)
    source_app: str = Field(default="eval-dataset", max_length=120)
    locale: str | None = Field(default="he", max_length=16)
    send_alerts: bool = False

    @model_validator(mode="after")
    def require_dataset(self) -> "EvalDatasetRunRequest":
        if not self.messages and not (self.dataset_text and self.dataset_text.strip()):
            raise ValueError("Provide dataset_text or messages.")
        return self


class EvalDatasetRunResponse(BaseModel):
    count: int
    child_user_id: UUID
    uid: str
    device_id: UUID
    start_day: date
    end_day: date
    finalized_days: list[EvalDatasetFinalizedDay]
    alerts_to_send: int
    whatsapp_sent: int
    whatsapp_skipped: int
    whatsapp_failed: int
    runtime: EvalRuntimeInfo
    timeline: EvalAlertTimelineResponse


class EvalDatasetJobStartResponse(BaseModel):
    job_id: str
    status: Literal["queued", "running", "succeeded", "failed"]
    total_messages: int


class EvalDatasetJobStatusResponse(BaseModel):
    job_id: str
    status: Literal["queued", "running", "succeeded", "failed"]
    total_messages: int
    processed_messages: int
    stage: str
    error: str | None = None
    result: EvalDatasetRunResponse | None = None


class EvalAlertUsersResponse(BaseModel):
    users: list[UUID]


class EvalAlertTimelineResponse(BaseModel):
    child_user_id: UUID
    start_day: date
    end_day: date
    days: list[AlertTimelineDay]


@router.get("/eval", response_class=HTMLResponse)
def eval_page() -> HTMLResponse:
    return HTMLResponse(REACT_EVAL_HTML, headers={"Cache-Control": "no-store"})


@router.get("/eval/conversations/usage", response_class=RedirectResponse)
def conversation_usage_page():
    return RedirectResponse("/eval", status_code=307)


@router.post("/eval/run", response_model=EvalRunResponse)
def run_eval(payload: EvalRunRequest) -> EvalRunResponse:
    results = []
    child_user_id = payload.child_user_id or uuid4()
    start_day = payload.start_day or datetime.now(UTC).date()
    for index, message in enumerate(payload.messages):
        occurred_at = datetime.now(UTC)
        if payload.one_message_per_day:
            occurred_at = datetime.combine(start_day + timedelta(days=index), time(12), tzinfo=UTC)
        request = IngestMessageRequest(
            event_id=uuid4(),
            child_user_id=child_user_id,
            device_id=uuid4(),
            occurred_at=occurred_at,
            source_type="manual",
            source_app=payload.source_app,
            text=message,
            locale=payload.locale,
        )
        result = process_message(
            request,
            debug=True,
            persist=payload.persist,
            create_vector=payload.create_vector,
            allow_model_fallback=False,
            eval_message_text=message,
        )
        results.append(
            {
                "event_id": str(request.event_id),
                "status": _status(result.stored_signal),
                "stored_signal": result.stored_signal.model_dump(),
                "logs": [entry.model_dump() for entry in result.logs],
            }
        )

    return EvalRunResponse(
        count=len(results),
        child_user_id=child_user_id,
        runtime=_runtime_info(),
        results=results,
    )


@router.post("/eval/datasets/run", response_model=EvalDatasetRunResponse)
def run_eval_dataset(payload: EvalDatasetRunRequest) -> EvalDatasetRunResponse:
    return _run_eval_dataset(payload)


@router.post("/eval/datasets/jobs", response_model=EvalDatasetJobStartResponse, status_code=202)
def start_eval_dataset_job(payload: EvalDatasetRunRequest) -> EvalDatasetJobStartResponse:
    messages = _dataset_messages(payload)
    store = _get_eval_signal_store()
    job_id = str(uuid4())
    store.create_eval_dataset_job(
        job_id=job_id,
        request_json=payload.model_dump(mode="json"),
        total_messages=len(messages),
    )
    _submit_eval_dataset_job(job_id)
    job = store.get_eval_dataset_job(job_id) or {}
    return EvalDatasetJobStartResponse(
        job_id=job_id,
        status=job.get("status", "queued"),
        total_messages=len(messages),
    )


@router.get("/eval/datasets/jobs/{job_id}", response_model=EvalDatasetJobStatusResponse)
def get_eval_dataset_job_status(job_id: str) -> EvalDatasetJobStatusResponse:
    store = _get_eval_signal_store()
    job = store.get_eval_dataset_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Eval dataset job was not found.")
    result = job.get("result")
    return EvalDatasetJobStatusResponse(
        job_id=job_id,
        status=job["status"],
        total_messages=int(job["total_messages"]),
        processed_messages=int(job["processed_messages"]),
        stage=job["stage"],
        error=job.get("error"),
        result=EvalDatasetRunResponse.model_validate(result) if result else None,
    )


def process_eval_dataset_job(job_id: str) -> dict[str, Any]:
    store = _get_eval_signal_store()
    job = store.get_eval_dataset_job(job_id)
    if not job:
        raise RuntimeError(f"Eval dataset job was not found: {job_id}")
    if job["status"] == "succeeded":
        return {"job_id": job_id, "status": "succeeded"}
    if not store.claim_eval_dataset_job(job_id):
        refreshed = store.get_eval_dataset_job(job_id)
        return {"job_id": job_id, "status": refreshed["status"] if refreshed else "missing"}

    try:
        payload = EvalDatasetRunRequest.model_validate(job["request"])
        result = _run_eval_dataset(
            payload,
            store=store,
            progress=lambda processed, stage: store.update_eval_dataset_job_progress(
                job_id=job_id,
                processed_messages=processed,
                stage=stage,
            ),
        )
        store.complete_eval_dataset_job(
            job_id=job_id,
            result_json=result.model_dump(mode="json"),
        )
        return {"job_id": job_id, "status": "succeeded"}
    except Exception as exc:
        store.fail_eval_dataset_job(job_id=job_id, error=f"{type(exc).__name__}: {exc}")
        raise


def _run_eval_dataset(
    payload: EvalDatasetRunRequest,
    *,
    store: SignalStore | None = None,
    progress: Callable[[int, str], None] | None = None,
) -> EvalDatasetRunResponse:
    messages = _dataset_messages(payload)
    child_user_id = payload.child_user_id or uuid4()
    device_id = payload.device_id or uuid4()
    uid = payload.uid.strip() if payload.uid and payload.uid.strip() else f"eval-{child_user_id}"

    store = store or _get_eval_signal_store()
    try:
        store.save_next_integration_mapping(
            child_user_id=child_user_id,
            device_id=device_id,
            uid=uid,
            external_device_id=str(device_id),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Signal store unavailable: {type(exc).__name__}: {exc}",
        ) from exc

    if progress:
        progress(0, "processing_messages")
    for index, message in enumerate(messages):
        occurred_at = _normalize_datetime(message.timestamp)
        request = IngestMessageRequest(
            event_id=uuid4(),
            child_user_id=child_user_id,
            device_id=device_id,
            occurred_at=occurred_at,
            source_type="manual",
            source_app=message.source_app or payload.source_app,
            text=message.message,
            locale=message.locale or payload.locale,
        )
        try:
            process_message(
                request,
                debug=False,
                persist=True,
                create_vector=False,
                allow_model_fallback=False,
                signal_store=store,
                eval_message_text=message.message,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Message {index + 1} failed pipeline processing: {type(exc).__name__}: {exc}",
            ) from exc
        if progress:
            progress(index + 1, "processing_messages")

    if progress:
        progress(len(messages), "finalizing_days")
    finalized_days = _finalize_dataset_days(
        child_user_id=child_user_id,
        days=sorted({_normalize_datetime(message.timestamp).date() for message in messages}),
        parent_phone=payload.parent_phone,
        uid=uid,
        send_alerts=payload.send_alerts,
        store=store,
    )
    if progress:
        progress(len(messages), "building_timeline")
    start_day = min(_normalize_datetime(message.timestamp).date() for message in messages)
    end_day = max(_normalize_datetime(message.timestamp).date() for message in messages)
    timeline = _build_timeline_response(
        child_user_id=child_user_id,
        start_day=start_day,
        days=(end_day - start_day).days + 1,
        store=store,
    )

    return EvalDatasetRunResponse(
        count=len(messages),
        child_user_id=child_user_id,
        uid=uid,
        device_id=device_id,
        start_day=start_day,
        end_day=end_day,
        finalized_days=finalized_days,
        alerts_to_send=sum(1 for day in finalized_days if day.decision and day.decision.should_send_push),
        whatsapp_sent=sum(1 for day in finalized_days if day.alert_delivery == "sent"),
        whatsapp_skipped=sum(1 for day in finalized_days if day.alert_delivery == "skipped"),
        whatsapp_failed=sum(1 for day in finalized_days if day.alert_delivery == "failed"),
        runtime=_runtime_info(),
        timeline=timeline,
    )


def _submit_eval_dataset_job(job_id: str) -> None:
    if settings.env.lower() == "production":
        _invoke_lambda_eval_dataset_job(job_id)
        return
    thread = Thread(target=_run_eval_dataset_job_in_background, args=(job_id,), daemon=True)
    thread.start()


def _run_eval_dataset_job_in_background(job_id: str) -> None:
    try:
        process_eval_dataset_job(job_id)
    except Exception:
        return


def _invoke_lambda_eval_dataset_job(job_id: str) -> None:
    function_name = os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    if not function_name:
        raise HTTPException(
            status_code=503,
            detail="AWS_LAMBDA_FUNCTION_NAME is missing; cannot start async Eval job.",
        )
    try:
        import boto3

        boto3.client("lambda").invoke(
            FunctionName=function_name,
            InvocationType="Event",
            Payload=json.dumps({"safe_mind_eval_dataset_job_id": job_id}).encode("utf-8"),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not start async Eval job: {type(exc).__name__}: {exc}",
        ) from exc


@router.get("/eval/alerts/users", response_model=EvalAlertUsersResponse)
def list_eval_alert_users() -> EvalAlertUsersResponse:
    try:
        store = _get_eval_signal_store()
        return EvalAlertUsersResponse(users=store.list_child_user_ids())
    except Exception as exc:
        _raise_store_unavailable(exc)


@router.get("/eval/alerts/timeline", response_model=EvalAlertTimelineResponse)
def get_eval_alert_timeline(
    child_user_id: UUID,
    start_day: date | None = None,
    days: int = 30,
) -> EvalAlertTimelineResponse:
    store = _get_eval_signal_store()
    return _build_timeline_response(child_user_id=child_user_id, start_day=start_day, days=days, store=store)


def _build_timeline_response(
    *,
    child_user_id: UUID,
    start_day: date | None,
    days: int,
    store,
) -> EvalAlertTimelineResponse:
    try:
        store.initialize()
        records = store.list_signal_records_for_child(child_user_id)
        previous_alert_days = store.list_parent_alert_days_for_child(child_user_id)
    except Exception as exc:
        _raise_store_unavailable(exc)
    if records:
        latest_day = records[-1].day
        resolved_days = max(days, 1)
        resolved_start_day = start_day or (latest_day - timedelta(days=resolved_days - 1))
    else:
        resolved_start_day = start_day or datetime.now(UTC).date()
        resolved_days = max(days, 1)
    end_day = resolved_start_day + timedelta(days=resolved_days - 1)
    timeline = build_alert_timeline(
        child_user_id=child_user_id,
        records=records,
        start_day=resolved_start_day,
        end_day=end_day,
        previous_alert_days=previous_alert_days,
    )
    return EvalAlertTimelineResponse(
        child_user_id=child_user_id,
        start_day=resolved_start_day,
        end_day=end_day,
        days=timeline,
    )


def _dataset_messages(payload: EvalDatasetRunRequest) -> list[EvalDatasetMessage]:
    if payload.messages:
        return sorted(payload.messages, key=lambda message: message.timestamp)
    if not payload.dataset_text:
        return []
    if payload.dataset_format == "json":
        return _parse_json_dataset(payload.dataset_text)
    return _parse_csv_dataset(payload.dataset_text)


def _get_eval_signal_store() -> SignalStore:
    store = get_signal_store()
    try:
        store.initialize()
        return store
    except Exception as exc:
        _raise_store_unavailable(exc)


def _raise_store_unavailable(exc: Exception) -> None:
    raise HTTPException(
        status_code=503,
        detail=(
            "Signal store unavailable. Eval uses the configured production-equivalent signal store. "
            "Fix the MongoDB connection and retry. "
            f"Root error: {type(exc).__name__}: {exc}"
        ),
    ) from exc


def _parse_csv_dataset(dataset_text: str) -> list[EvalDatasetMessage]:
    reader = csv.DictReader(StringIO(dataset_text.strip("\ufeff \n\r\t")))
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="CSV must include a header row.")
    rows: list[EvalDatasetMessage] = []
    for line_number, row in enumerate(reader, start=2):
        timestamp_value = _first_value(row, "timestamp", "occurred_at", "datetime", "date")
        message_value = _first_value(row, "message", "text", "content")
        if not timestamp_value or not message_value:
            raise HTTPException(
                status_code=422,
                detail=f"CSV line {line_number} must include timestamp and message.",
            )
        rows.append(
            EvalDatasetMessage(
                timestamp=_parse_datetime(timestamp_value, line_number=line_number),
                message=message_value,
                source_app=_first_value(row, "source_app", "sourceApp"),
                locale=_first_value(row, "locale"),
            )
        )
    if not rows:
        raise HTTPException(status_code=422, detail="CSV dataset must include at least one message row.")
    return sorted(rows, key=lambda message: message.timestamp)


def _parse_json_dataset(dataset_text: str) -> list[EvalDatasetMessage]:
    try:
        payload = json.loads(dataset_text)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid JSON dataset: {exc}") from exc
    raw_messages: Any = payload.get("messages") if isinstance(payload, dict) else payload
    if not isinstance(raw_messages, list):
        raise HTTPException(status_code=422, detail="JSON dataset must be an array or an object with messages.")
    messages: list[EvalDatasetMessage] = []
    for index, raw_message in enumerate(raw_messages, start=1):
        if not isinstance(raw_message, dict):
            raise HTTPException(status_code=422, detail=f"JSON message {index} must be an object.")
        timestamp_value = raw_message.get("timestamp") or raw_message.get("occurred_at") or raw_message.get("datetime")
        message_value = raw_message.get("message") or raw_message.get("text") or raw_message.get("content")
        if not timestamp_value or not message_value:
            raise HTTPException(status_code=422, detail=f"JSON message {index} must include timestamp and message.")
        messages.append(
            EvalDatasetMessage(
                timestamp=_parse_datetime(str(timestamp_value), line_number=index),
                message=str(message_value),
                source_app=raw_message.get("source_app") or raw_message.get("sourceApp"),
                locale=raw_message.get("locale"),
            )
        )
    if not messages:
        raise HTTPException(status_code=422, detail="JSON dataset must include at least one message.")
    return sorted(messages, key=lambda message: message.timestamp)


def _first_value(row: dict[str, str], *keys: str) -> str | None:
    normalized = {key.strip().lower(): value for key, value in row.items() if key is not None}
    for key in keys:
        value = normalized.get(key.lower())
        if value is not None and value.strip():
            return value.strip()
    return None


def _parse_datetime(value: str, *, line_number: int) -> datetime:
    normalized = value.strip().replace("Z", "+00:00")
    try:
        return _normalize_datetime(datetime.fromisoformat(normalized))
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid timestamp on row {line_number}: use ISO format like 2026-01-03 09:15.",
        ) from exc


def _normalize_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _finalize_dataset_days(
    *,
    child_user_id: UUID,
    days: list[date],
    parent_phone: str | None,
    uid: str,
    send_alerts: bool,
    store,
) -> list[EvalDatasetFinalizedDay]:
    finalized: list[EvalDatasetFinalizedDay] = []
    for day in days:
        decision = finalize_alert_day(child_user_id=child_user_id, target_day=day, store=store)
        delivery: Literal["not_needed", "dry_run", "sent", "skipped", "failed"] = "not_needed"
        whatsapp_result: WhatsAppSendResult | None = None
        if decision and decision.should_send_push:
            if not send_alerts:
                delivery = "dry_run"
            elif not parent_phone or not parent_phone.strip():
                delivery = "skipped"
                whatsapp_result = WhatsAppSendResult(sent=False, skipped=True, error="parent_phone_missing")
            else:
                whatsapp_result = send_parent_whatsapp_alert(
                    decision=decision,
                    contact=ParentContact(uid=uid, parent_phone=parent_phone.strip()),
                )
                if whatsapp_result.sent:
                    delivery = "sent"
                elif whatsapp_result.skipped:
                    delivery = "skipped"
                else:
                    delivery = "failed"
        finalized.append(
            EvalDatasetFinalizedDay(
                day=day,
                decision=decision,
                alert_delivery=delivery,
                whatsapp_result=whatsapp_result,
            )
        )
    return finalized


def _status(stored_signal: StoredSignal) -> Literal["stored", "preview", "no_vector"]:
    if stored_signal.stored:
        return "stored"
    if stored_signal.embedding_model:
        return "preview"
    return "no_vector"


def _runtime_info() -> EvalRuntimeInfo:
    analyzer_model = None
    if settings.psychological_analyzer_provider == "openai":
        analyzer_model = settings.openai_psychological_analyzer_model
    elif settings.psychological_analyzer_provider == "bedrock":
        analyzer_model = settings.bedrock_psychological_analyzer_model

    return EvalRuntimeInfo(
        psychological_analyzer_provider=settings.psychological_analyzer_provider,
        psychological_analyzer_model=analyzer_model,
        embedding_provider="openai" if settings.enable_embeddings and settings.openai_api_key else None,
        embedding_model=settings.openai_embedding_model if settings.enable_embeddings and settings.openai_api_key else None,
        strict_model_eval=True,
    )
