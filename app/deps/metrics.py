from fastapi import Header, HTTPException, status

from app.config import settings


def verify_metrics_token(authorization: str | None = Header(None)):
    if not settings.metrics_secret or authorization != f"Bearer {settings.metrics_secret}":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="this route doesn't exists",
        )