import json

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.job import create_job


async def enqueue_welcome_email(
    db: AsyncSession,
    *,
    email: str,
    username: str,
) -> None:
    payload = json.dumps({"email": email, "username": username})
    await create_job(
        db,
        type="send_welcome_email",
        payload=payload,
        delivery_semantics="at_least_once",
        max_retries=3,
    )


async def enqueue_login_email(
    db: AsyncSession,
    *,
    email: str,
    username: str,
) -> None:
    payload = json.dumps({"email": email, "username": username})
    await create_job(
        db,
        type="send_login_email",
        payload=payload,
        delivery_semantics="at_least_once",
        max_retries=3,
    )