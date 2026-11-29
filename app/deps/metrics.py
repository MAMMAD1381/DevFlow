import secrets

from fastapi import Header, HTTPException, status

from app.config import settings


def verify_metrics_token(authorization: str | None = Header(None)):
    expected = f"Bearer {settings.metrics_secret}" if settings.metrics_secret else ""
    if (
        authorization is None
        or not settings.metrics_secret
        or not secrets.compare_digest(
            authorization.encode("utf-8"), expected.encode("utf-8")
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="this route doesn't exists",
        )
