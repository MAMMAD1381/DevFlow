import asyncio
import json
import logging
from contextlib import suppress

from aio_pika import ExchangeType
from opentelemetry import trace
from opentelemetry.trace import SpanKind

from app.rabbitmq import JOB_COMPLETED_EXCHANGE, RabbitMQ
from app.tracing import extract_trace_context
from app.websockets.manager import ConnectionManager

logger = logging.getLogger(__name__)


async def consume_job_completed(manager: ConnectionManager) -> None:
    """Consume job-completed events and push WebSocket notifications."""
    while True:
        channel = None
        try:
            channel = await RabbitMQ.open_channel(prefetch_count=10)
            if channel is None:
                await RabbitMQ.init()
                channel = await RabbitMQ.open_channel(prefetch_count=10)

            if channel is None:
                logger.warning(
                    "rabbitmq unavailable, retrying job-completed consumer in 5s"
                )
                await asyncio.sleep(5)
                continue

            exchange = await channel.declare_exchange(
                JOB_COMPLETED_EXCHANGE, ExchangeType.FANOUT, durable=True
            )
            queue = await channel.declare_queue(
                "", exclusive=True, auto_delete=True
            )
            await queue.bind(exchange)
            tracer = trace.get_tracer(__name__)
            async with queue.iterator() as queue_iter:
                async for message in queue_iter:
                    async with message.process():
                        parent_ctx = extract_trace_context(
                            getattr(message, "headers", None)
                        )
                        with tracer.start_as_current_span(
                            f"rabbitmq.consume {JOB_COMPLETED_EXCHANGE}",
                            context=parent_ctx,
                            kind=SpanKind.CONSUMER,
                        ):
                            try:
                                payload = json.loads(message.body.decode())
                                user_id = payload.get("user_id")
                                notification = payload.get("notification", {})
                                if user_id is not None:
                                    await manager.push_notification(
                                        user_id, notification
                                    )
                                    logger.info(
                                        "pushed job-completed notification",
                                        extra={
                                            "user_id": user_id,
                                            "notification": notification,
                                        },
                                    )
                            except Exception as e:
                                logger.error(
                                    "job-completed consumer error",
                                    extra={"error": str(e)},
                                )
        except asyncio.CancelledError:
            logger.info("job-completed consumer cancelled")
            raise
        except Exception as e:
            logger.warning(
                "job-completed consumer disconnected, reconnecting in 5s",
                extra={"error": str(e)},
            )
            await asyncio.sleep(5)
        finally:
            if channel is not None and not channel.is_closed:
                with suppress(Exception):
                    await channel.close()