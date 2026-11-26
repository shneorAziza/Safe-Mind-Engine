from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from safe_mind.core.config import settings
from safe_mind.storage.app_access import AppAccessStore, normalize_access_phone
from safe_mind.storage.factory import SignalStore, get_signal_store
from safe_mind.storage.mongo_store import MongoSignalStore


def get_app_access(store: SignalStore | None = None) -> AppAccessStore:
    if store is None:
        store = get_signal_store()
    if not isinstance(store, MongoSignalStore):
        raise HTTPException(503, "App access management requires MongoDB.")
    return AppAccessStore(store)


def require_access_admin(request: Request, response: Response) -> None:
    # The parent Eval router checks the supplied Basic credentials.
    if not settings.eval_auth_password:
        raise HTTPException(503, "Eval authentication must be configured to manage app access.")
    if request.method == "POST":
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            raise HTTPException(415, "Send an application/json request.")
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/eval/app-access", dependencies=[Depends(require_access_admin)],
)


class PhoneRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=40)

    def normalized(self) -> str:
        phone = normalize_access_phone(self.phone)
        if phone is None:
            raise HTTPException(422, "Enter an Israeli or international phone number.")
        return phone


@router.get("")
def list_app_access() -> dict:
    return {"enabled": settings.phone_allowlist_enabled, **get_app_access().overview()}


@router.post("")
def add_app_access(payload: PhoneRequest) -> dict:
    get_app_access().add(payload.normalized())
    return {"added": True}


@router.post("/remove")
def remove_app_access(payload: PhoneRequest) -> dict:
    return {"revokedDevices": get_app_access().remove(payload.normalized())}


@router.post("/reconcile")
def reconcile_app_access() -> dict:
    if not settings.phone_allowlist_enabled:
        raise HTTPException(409, "Enable app access enforcement before revoking unapproved devices.")
    return {"revokedDevices": get_app_access().revoke_unapproved()}
