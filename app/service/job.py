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
    published = await RabbitMQ.publish("devflow_notifications", {"job_id": str(job.id)})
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
    published = await RabbitMQ.publish("devflow_notifications", {"job_id": str(job.id)})
    if published is False:
        logger.warning(
            "job created but not published to rabbitmq; awaiting reconcile",
            extra={"job_id": str(job.id), "job_type": job.type},
        )


async def enqueue_signup_verification_email(
    db: AsyncSession,
    *,
    email: str,
    username: str,
    code: str,
    expire_minutes: int,
) -> None:
    job = await create_job(
        db,
        type="send_signup_verification_email",
        payload=json.dumps(
            {
                "email": email,
                "username": username,
                "code": code,
                "expire_minutes": expire_minutes,
            }
        ),
        delivery_semantics="at_least_once",
        max_retries=3,
    )
    published = await RabbitMQ.publish("devflow_notifications", {"job_id": str(job.id)})
    if published is False:
        logger.warning(
            "job created but not published to rabbitmq; awaiting reconcile",
            extra={"job_id": str(job.id), "job_type": job.type},
        )


async def enqueue_email_change_verification_email(
    db: AsyncSession,
    *,
    user_id: int,
    email: str,
    username: str,
    code: str,
    expire_minutes: int,
) -> None:
    job = await create_job(
        db,
        type="send_email_change_verification_email",
        payload=json.dumps(
            {
                "user_id": user_id,
                "email": email,
                "username": username,
                "code": code,
                "expire_minutes": expire_minutes,
            }
        ),
        delivery_semantics="at_least_once",
        max_retries=3,
    )
    published = await RabbitMQ.publish("devflow_notifications", {"job_id": str(job.id)})
    if published is False:
        logger.warning(
            "job created but not published to rabbitmq; awaiting reconcile",
            extra={"job_id": str(job.id), "job_type": job.type},
        )


async def enqueue_phone_verification_otp(
    db: AsyncSession,
    *,
    user_id: int,
    email: str,
    username: str,
    phone: str,
    code: str,
    expire_minutes: int,
) -> None:
    job = await create_job(
        db,
        type="send_phone_verification_otp",
        payload=json.dumps(
            {
                "user_id": user_id,
                "email": email,
                "username": username,
                "phone": phone,
                "code": code,
                "expire_minutes": expire_minutes,
            }
        ),
        delivery_semantics="at_least_once",
        max_retries=3,
    )
    published = await RabbitMQ.publish("devflow_notifications", {"job_id": str(job.id)})
    if published is False:
        logger.warning(
            "job created but not published to rabbitmq; awaiting reconcile",
            extra={"job_id": str(job.id), "job_type": job.type},
        )


async def enqueue_password_reset_email(
    db: AsyncSession,
    *,
    user_id: int,
    email: str,
    username: str,
    code: str,
    expire_minutes: int,
) -> None:
    job = await create_job(
        db,
        type="send_password_reset_email",
        payload=json.dumps(
            {
                "user_id": user_id,
                "email": email,
                "username": username,
                "code": code,
                "expire_minutes": expire_minutes,
            }
        ),
        delivery_semantics="at_least_once",
        max_retries=3,
    )
    published = await RabbitMQ.publish("devflow_notifications", {"job_id": str(job.id)})
    if published is False:
        logger.warning(
            "job created but not published to rabbitmq; awaiting reconcile",
            extra={"job_id": str(job.id), "job_type": job.type},
        )
