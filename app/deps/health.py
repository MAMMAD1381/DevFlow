import secrets

from fastapi import Header, HTTPException, status

from app.config import settings


def verify_health_token(x_health_token: str | None = Header(None)):
    expected = settings.health_check_secret
    if (
        x_health_token is None
        or not expected
        or not secrets.compare_digest(
            x_health_token.encode("utf-8"), expected.encode("utf-8")
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid health check token",
        )
