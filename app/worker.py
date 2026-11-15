import asyncio
import json
import logging

from sqlalchemy import update

from app.crud.job import (
    claim_job,
    complete_job,
    fail_job,
    get_job,
    increment_retry,
    recover_stale_running_jobs,
)
from app.database import SessionLocal
from app.models.job import Job
from app.rabbitmq import RabbitMQ
from app.service.notification import send_login_email, send_welcome_email

logger = logging.getLogger(__name__)

QUEUE_NAME = "devflow_notifications"
JOB_COMPLETED_QUEUE = "devflow_job_completed"
BACKPRESSURE_THRESHOLD = 100


async def count_pending(db) -> int:
    from sqlalchemy import func, select

    from app.models.job import Job
    result = await db.execute(select(func.count(Job.id)).where(Job.status == "pending"))
    return result.scalar_one()


async def process_job(db, payload: dict) -> bool:
    """Process a single job message. Returns True if message should be acked."""
    job_id = payload.get("job_id")
    if not job_id:
        logger.error("message missing job_id", extra={"payload": payload})
        return True

    # Claim the job atomically
    job = await claim_job(db, job_id)
    if job is None:
        # Job already claimed or completed by another worker
        return True

    # Check backpressure
    pending_count = await count_pending(db)
    if pending_count > BACKPRESSURE_THRESHOLD:
        # Release job back to pending, don't process yet
        job.status = "pending"
        job.started_at = None
        await db.commit()
        logger.warning("backpressure threshold reached, releasing job", extra={"job_id": job_id})
        return False  # Don't ack, message will be requeued

    try:
        data = json.loads(job.payload)

        if job.type == "send_welcome_email":
            await send_welcome_email(data["email"], data["username"])
            message = {"type": "welcome_email", "message": f"Welcome, {data['username']}!"}
        elif job.type == "send_login_email":
            await send_login_email(data["email"], data["username"])
            message = {"type": "login_email", "message": f"{data['username']} logged in."}
        else:
            logger.error("unknown job type", extra={"type": job.type, "job_id": job_id})
            await fail_job(db, job_id, f"unknown job type: {job.type}")
            return True

        await complete_job(db, job_id)

        # Publish job-completed event so the main app can push WebSocket notifications
        user_id = data.get("user_id")
        if user_id is None:
            # Try to fetch the job to get user_id from payload if not present
            job_row = await get_job(db, job_id)
            if job_row:
                try:
                    payload_data = json.loads(job_row.payload)
                    user_id = payload_data.get("user_id")
                except Exception:
                    user_id = None

            if user_id is not None:
                try:
                    await RabbitMQ.publish(
                        JOB_COMPLETED_QUEUE,
                        {"user_id": user_id, "notification": message},
                    )
                except Exception as notify_err:
                    logger.warning(
                        "failed to publish job-completed notification",
                        extra={"job_id": job_id, "error": str(notify_err)},
                    )

        return True

    except Exception as e:
        logger.error("job processing failed", extra={"job_id": job_id, "error": str(e)})
        await increment_retry(db, job_id)

        # Check if max retries exceeded
        job_row = await get_job(db, job_id)
        if job_row and job_row.retry_count >= job_row.max_retries:
            await fail_job(db, job_id, str(e))
            return True  # ack, don't retry again

        # Reset to pending for retry
        await db.execute(
            update(Job)
            .where(Job.id == job_id)
            .values(status="pending", started_at=None)
        )
        await db.commit()
        return False  # Don't ack, will be requeued by RabbitMQ


async def recover_stale_jobs(lease_seconds: int = 300) -> int:
    """Reset stale running jobs (or fail at max_retries) and re-publish them."""
    async with SessionLocal() as db:
        requeued = await recover_stale_running_jobs(db, lease_seconds=lease_seconds)

    for job in requeued:
        await RabbitMQ.publish(QUEUE_NAME, {"job_id": str(job.id)})

    if requeued:
        logger.info("re-published recovered stale jobs", extra={"count": len(requeued)})
    return len(requeued)


async def _handle_message(payload: dict) -> None:
    async with SessionLocal() as db:
        await process_job(db, payload)


async def worker_loop() -> None:
    """Main worker loop.

    Keeps reconnecting to RabbitMQ if the connection is lost, so the worker
    does not exit when the broker is slow to become available or temporarily
    unreachable.
    """
    while True:
        await RabbitMQ.init()
        if RabbitMQ.get_channel() is not None:
            await recover_stale_jobs()

        await RabbitMQ.consume(QUEUE_NAME, _handle_message)

        # consume() returned — connection was lost. Wait and reconnect.
        logger.warning("rabbitmq consume loop ended, reconnecting in 5 seconds")
        await asyncio.sleep(5)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(worker_loop())


if __name__ == "__main__":
    main()