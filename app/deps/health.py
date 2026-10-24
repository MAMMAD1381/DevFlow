from fastapi import Header, HTTPException, status

from app.config import settings


def verify_health_token(x_health_token: str | None = Header(None)):
    if x_health_token != settings.health_check_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid health check token",
        )
