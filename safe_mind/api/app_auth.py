import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, model_validator

from safe_mind.analysis.android_transcripts import CapturedTurn
from safe_mind.analysis.conversations import run_direct, submit_batch, transcript_byte_budget
from safe_mind.api.app_access import get_app_access
from safe_mind.core.config import settings
from safe_mind.integrations.sms_verification import send_verification_code
from safe_mind.pipeline import process_message
from safe_mind.schemas.ingestion import (
    AndroidMessageAck,
    AndroidMessagesResponse,
    AppAcceptedMessage,
    AppMessagesResponse,
    IngestMessageRequest,
    StoredSignalAck,
)
from safe_mind.storage.factory import get_signal_store
from safe_mind.storage.app_access import normalize_access_phone
from safe_mind.storage.conversations import AppSessionExpired, ConversationQuotaExceeded, get_conversation_store
from safe_mind.storage.models import AppUser

router = APIRouter(prefix="/v1", tags=["app-auth"])


class StartAuthRequest(BaseModel):
    device_id: str = Field(alias="deviceId", min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=120)
    phone_number: str = Field(alias="phoneNumber", min_length=5, max_length=40)

    model_config = ConfigDict(populate_by_name=True)


class StartAuthResponse(BaseModel):
    challenge_id: str = Field(alias="challengeId")
    status: Literal["verification_sent"]
    expires_at: datetime = Field(alias="expiresAt")

    model_config = ConfigDict(populate_by_name=True)


class VerifyAuthRequest(BaseModel):
    challenge_id: str = Field(alias="challengeId", min_length=1, max_length=80)
    phone_number: str = Field(alias="phoneNumber", min_length=5, max_length=40)
    code: str = Field(min_length=4, max_length=12)

    model_config = ConfigDict(populate_by_name=True)


class AuthUserResponse(BaseModel):
    child_user_id: UUID = Field(alias="childUserId")
    device_id: UUID = Field(alias="deviceId")
    external_device_id: str = Field(alias="externalDeviceId")
    name: str
    phone_number: str = Field(alias="phoneNumber")

    model_config = ConfigDict(populate_by_name=True)


class VerifyAuthResponse(AuthUserResponse):
    token: str


class UpdateNameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class AppPingRequest(BaseModel):
    device_id: str = Field(alias="deviceId", min_length=1, max_length=200)


class AppMessageItem(BaseModel):
    message_id: str | None = Field(default=None, alias="messageId", max_length=200)
    event_id: UUID | None = Field(default=None, alias="eventId")
    occurred_at: datetime | None = Field(default=None, alias="occurredAt")
    timestamp: int | None = Field(default=None, ge=0)
    source_type: Literal["notification", "share_intent", "accessibility", "manual"] = Field(
        default="notification",
        alias="sourceType",
    )
    source_app: str | None = Field(default=None, alias="sourceApp", max_length=120)
    text: str = Field(min_length=1, max_length=10000)
    locale: str | None = Field(default=None, max_length=16)
    sender: str | None = None

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="after")
    def require_message_time(self) -> "AppMessageItem":
        if self.occurred_at is None and self.timestamp is None:
            raise ValueError("Provide occurredAt or timestamp.")
        return self

    def resolved_occurred_at(self) -> datetime:
        if self.occurred_at is not None:
            return self.occurred_at
        if self.timestamp is None:
            raise ValueError("Provide occurredAt or timestamp.")
        return datetime.fromtimestamp(self.timestamp / 1000, tz=UTC)


class AppMessagesRequest(BaseModel):
    device_id: str = Field(alias="deviceId", min_length=1, max_length=200)
    messages: list[AppMessageItem] = Field(min_length=1, max_length=100)

    model_config = ConfigDict(populate_by_name=True)


def require_app_user(authorization: str | None = Header(default=None)) -> AppUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="App authentication required.",
        )
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="App authentication required.",
        )
    store = get_signal_store()
    user = store.get_app_user_by_token_hash(_hash_secret(token))
    if user is None or (
        settings.phone_allowlist_enabled
        and get_app_access(store).approval(normalize_access_phone(user.parent_phone)) is None
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid app token.",
        )
    return user


@router.post("/auth/start", response_model=StartAuthResponse)
def start_auth(payload: StartAuthRequest) -> StartAuthResponse:
    store = get_signal_store()
    store.initialize()
    phone_number = _normalize_phone(payload.phone_number)
    access = get_app_access(store) if settings.phone_allowlist_enabled else None
    approval = None
    identity = None
    destination = phone_number
    if access is not None:
        canonical = normalize_access_phone(payload.phone_number)
        approval = access.approval(canonical)
        if canonical is None or approval is None:
            raise _app_access_denied()
        identity = access.existing_identity(canonical, payload.device_id, phone_number)
        destination = phone_number = canonical

    code = _verification_code()
    challenge_id = str(uuid4())
    if identity is None:
        child_user_id = _stable_uuid("app-user", phone_number, payload.device_id)
        device_id = _stable_uuid("app-device", phone_number, payload.device_id)
    else:
        child_user_id, device_id, phone_number = identity
    expires_at = datetime.now(UTC) + timedelta(minutes=10)

    send_result = send_verification_code(phone_number=destination, code=code)
    if not send_result.sent:
        detail = "Verification code delivery failed."
        if send_result.error:
            detail = f"{detail} {send_result.error}"
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        )

    challenge = dict(
        challenge_id=challenge_id,
        child_user_id=child_user_id,
        device_id=device_id,
        external_device_id=payload.device_id,
        name=payload.name.strip(),
        parent_phone=phone_number,
        code_hash=_hash_secret(code),
        expires_at=expires_at,
    )
    if access is None:
        store.create_login_challenge(**challenge)
    elif not access.create_challenge(canonical, approval, **challenge):
        raise _app_access_denied()

    return StartAuthResponse(
        challenge_id=challenge_id,
        status="verification_sent",
        expires_at=expires_at,
    )


@router.post("/auth/verify", response_model=VerifyAuthResponse)
def verify_auth(payload: VerifyAuthRequest) -> VerifyAuthResponse:
    store = get_signal_store()
    store.initialize()
    challenge = dict(
        challenge_id=payload.challenge_id,
        parent_phone=_normalize_phone(payload.phone_number),
        code_hash=_hash_secret(payload.code),
        now=datetime.now(UTC),
    )
    token = secrets.token_urlsafe(48)
    if settings.phone_allowlist_enabled:
        approved, user = get_app_access(store).verify(
            normalize_access_phone(payload.phone_number), token_hash=_hash_secret(token), **challenge,
        )
        if not approved:
            raise _app_access_denied()
        if user is None:
            raise _invalid_verification_code()
        return _auth_response(user, token=token)

    pending_user = store.consume_login_challenge(**challenge)
    if pending_user is None:
        raise _invalid_verification_code()

    user = store.upsert_app_user(
        child_user_id=pending_user.child_user_id,
        device_id=pending_user.device_id,
        external_device_id=pending_user.external_device_id,
        name=pending_user.name,
        parent_phone=pending_user.parent_phone,
        token_hash=_hash_secret(token),
    )
    return _auth_response(user, token=token)


def _app_access_denied() -> HTTPException:
    return HTTPException(403, "App access is not available for this number.")


def _invalid_verification_code() -> HTTPException:
    return HTTPException(400, "Invalid or expired verification code.")


@router.get("/me", response_model=AuthUserResponse)
def get_me(user: AppUser = Depends(require_app_user)) -> AuthUserResponse:
    return _user_response(user)


@router.patch("/me", response_model=AuthUserResponse)
def update_me(
    payload: UpdateNameRequest,
    user: AppUser = Depends(require_app_user),
) -> AuthUserResponse:
    store = get_signal_store()
    updated = store.update_app_user_name(child_user_id=user.child_user_id, name=payload.name.strip())
    return _user_response(updated)


@router.post("/app/ping", status_code=status.HTTP_204_NO_CONTENT)
def ping_app(payload: AppPingRequest, user: AppUser = Depends(require_app_user)) -> None:
    _require_registered_device(payload.device_id, user)
    if not get_signal_store().record_app_ping(user.token_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid app token.")


def _require_registered_device(device_id: str, user: AppUser) -> None:
    if device_id != user.external_device_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Device id does not match the authenticated user.",
        )


@router.post(
    "/app/messages",
    response_model=AppMessagesResponse | AndroidMessagesResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def ingest_app_messages(
    payload: AppMessagesRequest,
    user: AppUser = Depends(require_app_user),
) -> AppMessagesResponse | AndroidMessagesResponse:
    _require_registered_device(payload.device_id, user)

    if settings.conversation_mode != "legacy":
        try:
            if settings.conversation_app_grouping and all(
                message.source_type == "accessibility" and message.sender is not None
                for message in payload.messages
            ):
                return _ingest_android_messages(payload, user)
            return _ingest_conversations(payload, user)
        except AppSessionExpired:
            raise _app_access_denied() from None

    events: list[AppAcceptedMessage] = []
    for message in payload.messages:
        event_id = message.event_id or _app_message_event_id(user=user, message=message)
        occurred_at = message.resolved_occurred_at()
        request = IngestMessageRequest(
            event_id=event_id,
            child_user_id=user.child_user_id,
            device_id=user.device_id,
            occurred_at=occurred_at,
            source_type=message.source_type,
            source_app=message.source_app,
            text=message.text,
            locale=message.locale,
        )
        result = process_message(request, debug=False, persist=settings.persist_signals)
        events.append(
            AppAcceptedMessage(
                message_id=message.message_id,
                event_id=event_id,
                status="accepted",
                stored_signal=StoredSignalAck(
                    stored=result.stored_signal.stored,
                    signal_id=result.stored_signal.signal_id,
                    daily_score_id=result.stored_signal.daily_score_id,
                ),
            )
        )

    return AppMessagesResponse(
        received=len(payload.messages),
        accepted=len(events),
        events=events,
    )


def _conversation_time(message: AppMessageItem) -> datetime:
    try:
        occurred_at = message.resolved_occurred_at()
        if occurred_at.tzinfo is None:
            occurred_at = occurred_at.replace(tzinfo=UTC)
        occurred_at = occurred_at.astimezone(UTC)
        if occurred_at.year == 9999:
            raise ValueError
    except (ValueError, OverflowError, OSError):
        raise HTTPException(status_code=422, detail="Invalid conversation timestamp.") from None
    return occurred_at


def _ingest_android_messages(payload: AppMessagesRequest, user: AppUser) -> AndroidMessagesResponse:
    store = get_conversation_store()
    user_id = str(user.child_user_id)
    keys = []
    turns = {}
    for message in payload.messages:
        occurred_at = _conversation_time(message)
        try:
            key = str(_app_message_event_id(user=user, message=message))
            if key not in turns:
                message.text.encode("utf-8")
                turns[key] = CapturedTurn.from_message(
                    occurred_at, message.source_app, message.sender, message.text,
                )
        except UnicodeEncodeError:
            raise HTTPException(422, "Invalid message encoding.") from None
        keys.append(key)

    mode = settings.conversation_mode
    job, assignments, transcripts = store.reserve_android(
        user_id, turns, mode, datetime.now(UTC), settings.conversation_daily_limit,
        transcript_byte_budget(settings.conversation_app_context_tokens),
        token_hash=user.token_hash,
    )
    if job:
        if mode == "direct":
            run_direct(store, job, transcripts)
        else:
            submit_batch(store, job, transcripts)

    event_ids = list(dict.fromkeys(key for ids in assignments.values() for key in ids))
    rows = store.get_events(user_id, event_ids)
    if not rows.keys() >= set(event_ids):
        raise AppSessionExpired()
    if any(
        rows[key]["status"] == "submitting"
        or (rows[key]["status"] == "failed" and rows[key]["attempt"] == 1)
        for key in transcripts
    ):
        raise _temporary_conversation_error()

    events = [
        _android_ack(message.message_id, [rows[event_id] for event_id in assignments[key]])
        for key, message in zip(keys, payload.messages)
    ]
    return AndroidMessagesResponse(
        received=len(keys), accepted=sum(event.status == "accepted" for event in events), events=events,
    )


def _android_ack(message_id: str | None, rows: list[dict]) -> AndroidMessageAck:
    states = {row["status"] for row in rows}
    if "skipped" in states:
        status, reason = "skipped", "daily_conversation_limit"
    elif "failed" in states:
        status, reason = "failed", "processing_failed"
    elif "submitting" in states:
        status, reason = "submitting", None
    else:
        status, reason = "accepted", None
    return AndroidMessageAck(
        message_id=message_id, event_id=UUID(rows[0]["event_id"]),
        event_ids=[UUID(row["event_id"]) for row in rows], status=status, reason=reason,
        stored_signal=(
            _conversation_ack(rows[0]) if states == {"completed"} else StoredSignalAck(stored=False)
        ),
    )


def _temporary_conversation_error() -> HTTPException:
    return HTTPException(
        status_code=503, detail="Conversation processing is temporarily unavailable.",
        headers={"Retry-After": "120"},
    )


def _ingest_conversations(payload: AppMessagesRequest, user: AppUser) -> AppMessagesResponse:
    store = get_conversation_store()
    user_id = str(user.child_user_id)
    now = datetime.now(UTC)
    keys = []
    items: dict[str, datetime] = {}
    transcripts: dict[str, str] = {}
    for message in payload.messages:
        occurred_at = _conversation_time(message)
        key = str(message.event_id or _app_message_event_id(user=user, message=message))
        keys.append(key)
        items.setdefault(key, occurred_at)
        transcripts.setdefault(key, message.text)
    mode = settings.conversation_mode
    try:
        job = store.reserve(user_id, items, mode, now, settings.conversation_daily_limit, token_hash=user.token_hash)
    except ConversationQuotaExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail={"code": "daily_conversation_limit", "remaining": exc.remaining},
            headers={"Retry-After": str(int((exc.reset_at - now).total_seconds()) + 1)},
        ) from None
    if job:
        if mode == "direct":
            run_direct(store, job, transcripts)
        else:
            submit_batch(store, job, transcripts)
    rows = store.get_events(user_id, keys)
    if not rows.keys() >= set(keys):
        raise AppSessionExpired()
    if any(rows[key]["status"] == "submitting" or (
        rows[key]["status"] == "failed" and rows[key]["attempt"] < 2
    ) for key in keys):
        raise _temporary_conversation_error()
    if any(rows[key]["status"] == "failed" for key in keys):
        raise HTTPException(status_code=502, detail="Conversation processing failed.")
    events = [
        AppAcceptedMessage(
            message_id=message.message_id, event_id=UUID(key), status="accepted",
            stored_signal=_conversation_ack(rows[key]),
        )
        for key, message in zip(keys, payload.messages)
    ]
    return AppMessagesResponse(received=len(keys), accepted=len(events), events=events)


class ConversationStatus(BaseModel):
    event_id: UUID = Field(serialization_alias="eventId")
    status: Literal["submitting", "pending", "completed", "failed", "skipped"]
    retryable: bool
    reason: Literal["daily_conversation_limit", "processing_failed"] | None = None
    stored_signal: StoredSignalAck = Field(serialization_alias="storedSignal")


@router.get("/app/messages/{event_id}", response_model=ConversationStatus)
def get_app_conversation(
    event_id: UUID, user: AppUser = Depends(require_app_user),
) -> ConversationStatus:
    if settings.signal_store_provider != "mongodb":
        raise HTTPException(status_code=404, detail="Conversation not found.")
    row = get_conversation_store().get_events(str(user.child_user_id), [str(event_id)]).get(str(event_id))
    if row is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationStatus(
        event_id=event_id, status=row["status"],
        retryable=row["status"] == "failed" and row["attempt"] < 2,
        reason="processing_failed" if row["status"] == "failed" else row.get("reason"),
        stored_signal=_conversation_ack(row),
    )


def _conversation_ack(row: dict) -> StoredSignalAck:
    if row["status"] != "completed":
        return StoredSignalAck(stored=False)
    return StoredSignalAck(
        stored=True, signal_id=row["event_id"], daily_score_id=f"{row['user_id']}:{row['day']}",
    )


def _auth_response(user: AppUser, *, token: str) -> VerifyAuthResponse:
    return VerifyAuthResponse(**_user_response(user).model_dump(), token=token)


def _user_response(user: AppUser) -> AuthUserResponse:
    return AuthUserResponse(
        child_user_id=user.child_user_id,
        device_id=user.device_id,
        external_device_id=user.external_device_id,
        name=user.name,
        phone_number=user.parent_phone,
    )


def _verification_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _normalize_phone(phone_number: str) -> str:
    return phone_number.strip().replace(" ", "").replace("-", "")


def _stable_uuid(*parts: str) -> UUID:
    return uuid5(NAMESPACE_URL, "safe-mind:" + ":".join(parts))


def _app_message_event_id(*, user: AppUser, message: AppMessageItem) -> UUID:
    occurred_at = message.resolved_occurred_at()
    stable_message_key = message.message_id or f"{occurred_at.isoformat()}:{message.text}"
    return _stable_uuid(
        "app-message",
        str(user.child_user_id),
        user.external_device_id,
        stable_message_key,
    )
