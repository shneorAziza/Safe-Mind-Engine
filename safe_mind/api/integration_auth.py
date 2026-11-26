import secrets

from fastapi import Header, HTTPException, status

from safe_mind.core.config import settings


def require_integration_auth(authorization: str | None = Header(default=None)) -> None:
    token = settings.integration_api_token
    if not token:
        if settings.env.lower() == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Integration API token is not configured.",
            )
        return

    expected = f"Bearer {token}"
    if authorization is None or not secrets.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Integration authentication required.",
        )
