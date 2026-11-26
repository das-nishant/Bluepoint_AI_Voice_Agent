"""Shared FastAPI dependencies (optional API key auth, correlation IDs)."""

from fastapi import Header, HTTPException, status

from bluepoint.config import get_settings


def require_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-KEY"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> None:
    """Enforce API key authentication when BLUEPOINT_API_KEY is configured."""
    configured = get_settings().bluepoint_api_key
    if not configured:
        return
    bearer = None
    if authorization and authorization.lower().startswith("bearer "):
        bearer = authorization[7:].strip()
    if x_api_key == configured or bearer == configured:
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API credentials.",
    )
