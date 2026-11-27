import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.job import create_job
from app.rabbitmq import RabbitMQ

logger = logging.getLogger(__name__)


async def enqueue_welcome_email(
    db: AsyncSession,
    *,
    user_id: int,
    email: str,
    username: str,
) -> None:
    job = await create_job(
        db,
        type="send_welcome_email",
        payload=json.dumps({"user_id": user_id, "email": email, "username": username}),
        delivery_semantics="at_least_once",
        max_retries=3,
    )
    published = await RabbitMQ.publish(
        "devflow_notifications", {"job_id": str(job.id)}
    )
    if published is False:
        logger.warning(
            "job created but not published to rabbitmq; awaiting reconcile",
            extra={"job_id": str(job.id), "job_type": job.type},
        )


async def enqueue_login_email(
    db: AsyncSession,
    *,
    user_id: int,
    email: str,
    username: str,
) -> None:
    job = await create_job(
        db,
        type="send_login_email",
        payload=json.dumps({"user_id": user_id, "email": email, "username": username}),
        delivery_semantics="at_least_once",
        max_retries=3,
    )
    published = await RabbitMQ.publish(
        "devflow_notifications", {"job_id": str(job.id)}
    )
    if published is False:
        logger.warning(
            "job created but not published to rabbitmq; awaiting reconcile",
            extra={"job_id": str(job.id), "job_type": job.type},
        )