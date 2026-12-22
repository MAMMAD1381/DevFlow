import asyncio
import json
import logging
from contextlib import suppress

from sqlalchemy import update

from app.config import settings
from app.crud.job import (
    claim_job,
    complete_job,
    delete_succeeded_jobs,
    fail_job,
    get_job,
    increment_retry,
    list_orphaned_pending_jobs,
    recover_stale_running_jobs,
)
from app.crud.refresh_token import delete_expired_refresh_tokens
from app.database import SessionLocal, engine
from app.logging_config import setup_logging
from app.models.job import Job
from app.profiling import setup_profiling
from app.rabbitmq import JOB_COMPLETED_EXCHANGE, RabbitMQ
from app.service.notification import (
    send_email_change_verification_email,
    send_login_email,
    send_password_reset_email,
    send_signup_verification_email,
    send_welcome_email,
)
from app.service.sms import send_phone_verification_otp
from app.tracing import setup_tracing

logger = logging.getLogger(__name__)

QUEUE_NAME = "devflow_notifications"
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
        logger.warning(
            "backpressure threshold reached, releasing job", extra={"job_id": job_id}
        )
        return False  # Don't ack, message will be requeued

    try:
        data = json.loads(job.payload)

        message: dict[str, object] | None = None
        if job.type == "send_welcome_email":
            await send_welcome_email(data["email"], data["username"])
            message = {
                "type": "welcome_email",
                "message": f"Welcome, {data['username']}!",
            }
        elif job.type == "send_login_email":
            await send_login_email(data["email"], data["username"])
            message = {
                "type": "login_email",
                "message": f"{data['username']} logged in.",
            }
        elif job.type == "send_signup_verification_email":
            await send_signup_verification_email(
                data["email"],
                data["username"],
                data["code"],
                int(data.get("expire_minutes", settings.otp_expire_minutes)),
            )
            data["code"] = "[REDACTED]"
            await db.execute(
                update(Job).where(Job.id == job_id).values(payload=json.dumps(data))
            )
        elif job.type == "send_email_change_verification_email":
            await send_email_change_verification_email(
                data["email"],
                data["username"],
                data["code"],
                int(data.get("expire_minutes", settings.otp_expire_minutes)),
            )
            data["code"] = "[REDACTED]"
            await db.execute(
                update(Job).where(Job.id == job_id).values(payload=json.dumps(data))
            )
        elif job.type == "send_phone_verification_otp":
            await send_phone_verification_otp(
                phone=data["phone"],
                code=data["code"],
                expire_minutes=int(
                    data.get("expire_minutes", settings.otp_expire_minutes)
                ),
                email=data.get("email"),
                username=data.get("username"),
            )
            data["code"] = "[REDACTED]"
            await db.execute(
                update(Job).where(Job.id == job_id).values(payload=json.dumps(data))
            )
        elif job.type == "send_password_reset_email":
            await send_password_reset_email(
                data["email"],
                data["username"],
                data["code"],
                int(data.get("expire_minutes", settings.otp_expire_minutes)),
            )
            data["code"] = "[REDACTED]"
            await db.execute(
                update(Job).where(Job.id == job_id).values(payload=json.dumps(data))
            )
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

        if user_id is not None and message is not None:
            try:
                await RabbitMQ.publish_fanout(
                    JOB_COMPLETED_EXCHANGE,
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
        if getattr(e, "permanent", False):
            await fail_job(db, job_id, str(e))
            return True  # permanent error: ack immediately, do not retry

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

    republished = 0
    for job in requeued:
        published = await RabbitMQ.publish(QUEUE_NAME, {"job_id": str(job.id)})
        if published is not False:
            republished += 1

    if republished:
        logger.info("re-published recovered stale jobs", extra={"count": republished})
    return republished


async def reconcile_pending_jobs(
    older_than_seconds: int = 60,
    max_age_seconds: int = 86400,
) -> int:
    """Re-publish orphaned pending jobs (and expire ones past max_age_seconds)."""
    async with SessionLocal() as db:
        orphaned = await list_orphaned_pending_jobs(
            db,
            older_than_seconds=older_than_seconds,
            max_age_seconds=max_age_seconds,
        )

    republished = 0
    for job in orphaned:
        published = await RabbitMQ.publish(QUEUE_NAME, {"job_id": str(job.id)})
        if published is not False:
            republished += 1
        else:
            logger.warning(
                "reconcile failed to re-publish orphaned pending job",
                extra={"job_id": str(job.id)},
            )

    if republished:
        logger.info("re-published orphaned pending jobs", extra={"count": republished})
    return republished


async def run_periodic_cleanup(
    succeeded_retention_days: int = 7,
) -> tuple[int, int]:
    """Delete expired refresh tokens and old succeeded jobs."""
    async with SessionLocal() as db:
        expired_tokens = await delete_expired_refresh_tokens(db)
        deleted_jobs = await delete_succeeded_jobs(
            db, older_than_days=succeeded_retention_days
        )

    if expired_tokens or deleted_jobs:
        logger.info(
            "periodic cleanup completed",
            extra={
                "expired_refresh_tokens": expired_tokens,
                "deleted_succeeded_jobs": deleted_jobs,
            },
        )
    return expired_tokens, deleted_jobs


async def _maintenance_loop(
    stop_event: asyncio.Event,
    interval_seconds: float = 60.0,
    cleanup_every_n_cycles: int = 60,
) -> None:
    cycle = 0
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            break
        except TimeoutError:
            pass

        cycle += 1
        try:
            await recover_stale_jobs()
            await reconcile_pending_jobs()
            if cycle % cleanup_every_n_cycles == 0:
                await run_periodic_cleanup()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning(
                "worker maintenance cycle failed",
                extra={"error": str(exc)},
            )


async def _handle_message(payload: dict) -> bool:
    async with SessionLocal() as db:
        return await process_job(db, payload)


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
            await reconcile_pending_jobs()

        stop_maintenance = asyncio.Event()
        maintenance_task = asyncio.create_task(_maintenance_loop(stop_maintenance))
        try:
            await RabbitMQ.consume(QUEUE_NAME, _handle_message)
        finally:
            stop_maintenance.set()
            maintenance_task.cancel()
            with suppress(asyncio.CancelledError):
                await maintenance_task

        # consume() returned ? connection was lost. Wait and reconnect.
        logger.warning("rabbitmq consume loop ended, reconnecting in 5 seconds")
        await asyncio.sleep(5)


def main() -> None:
    setup_logging(service="devflow-worker", environment=settings.environment)
    setup_tracing(
        service_name="devflow-worker",
        environment=settings.environment,
        db_engine=engine.sync_engine,
        otel_enabled=settings.otel_enabled,
        otlp_endpoint=settings.otel_exporter_otlp_endpoint,
    )
    setup_profiling(
        service_name="devflow-worker",
        environment=settings.environment,
        server_address=settings.pyroscope_server_address,
    )
    asyncio.run(worker_loop())


if __name__ == "__main__":
    main()
