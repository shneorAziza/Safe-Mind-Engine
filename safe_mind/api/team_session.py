import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

from safe_mind.core.config import settings
from safe_mind.storage.conversations import get_conversation_store

COOKIE = "safemind_team"
SESSION_AGE = timedelta(hours=12)
LOGIN_WINDOW = 600
MAX_LOGIN_ATTEMPTS = 10
router = APIRouter(prefix="/admin/api/session", include_in_schema=False)


class Credentials(BaseModel):
    username: str = Field(max_length=256)
    password: str = Field(max_length=1024)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _db():
    return get_conversation_store().db


def same_origin(request: Request) -> None:
    try:
        origin = urlsplit(request.headers.get("origin", ""))
    except ValueError:
        raise HTTPException(403, "מקור הבקשה אינו תקין.") from None
    if (
        origin.scheme not in {"https", "http"}
        or origin.scheme != request.url.scheme
        or origin.netloc != request.url.netloc
        or origin.path or origin.query or origin.fragment
    ):
        raise HTTPException(403, "הפעולה חייבת להתבצע מתוך מערכת הניהול.")


def has_session(request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    if not token or len(token) != 43 or settings.signal_store_provider != "mongodb":
        return False
    return _db().team_sessions.find_one(
        {"_id": _hash(token), "expires_at": {"$gt": datetime.now(UTC)}}, {"_id": 1},
    ) is not None


def require_team(request: Request) -> None:
    if not has_session(request):
        raise HTTPException(401, "יש להתחבר למערכת הניהול.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        same_origin(request)


@router.post("")
def login(payload: Credentials, request: Request, response: Response) -> dict:
    same_origin(request)
    password = settings.eval_auth_password
    if not password:
        raise HTTPException(503, "כניסת הצוות טרם הוגדרה.")
    now = datetime.now(UTC)
    address = request.client.host if request.client else "unknown"
    bucket = int(now.timestamp()) // LOGIN_WINDOW
    db = _db()
    attempts = db.team_login_attempts.find_one_and_update(
        {"_id": f"{_hash(address)}:{bucket}"},
        {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": now + timedelta(minutes=20)}},
        upsert=True, return_document=ReturnDocument.AFTER,
    )
    if attempts["count"] > MAX_LOGIN_ATTEMPTS:
        raise HTTPException(429, "יותר מדי ניסיונות כניסה. אפשר לנסות שוב בעוד כמה דקות.")
    username_ok = secrets.compare_digest(payload.username.encode(), settings.eval_auth_username.encode())
    password_ok = secrets.compare_digest(payload.password.encode(), password.encode())
    if not (username_ok and password_ok):
        raise HTTPException(401, "שם המשתמש או הסיסמה שגויים.")
    old = request.cookies.get(COOKIE)
    if old and len(old) == 43:
        db.team_sessions.delete_one({"_id": _hash(old)})
    token = secrets.token_urlsafe(32)
    db.team_sessions.insert_one({"_id": _hash(token), "expires_at": now + SESSION_AGE})
    response.set_cookie(
        COOKIE, token, max_age=int(SESSION_AGE.total_seconds()),
        secure=True, httponly=True, samesite="lax",
    )
    return {"authenticated": True}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    same_origin(request)
    token = request.cookies.get(COOKIE)
    if token and len(token) == 43:
        _db().team_sessions.delete_one({"_id": _hash(token)})
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="lax")
    return {"authenticated": False}
