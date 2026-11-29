import asyncio
import json
import logging
from collections.abc import Callable
from typing import Any

import aio_pika
from aio_pika import ExchangeType
from aio_pika.abc import AbstractRobustChannel, AbstractRobustConnection
from opentelemetry import trace
from opentelemetry.trace import SpanKind, StatusCode

from app.config import settings
from app.tracing import extract_trace_context, inject_trace_context

logger = logging.getLogger(__name__)

JOB_COMPLETED_EXCHANGE = "devflow_job_completed_fanout"


class RabbitMQ:
    _connection: AbstractRobustConnection | None = None
    _channel: AbstractRobustChannel | None = None

    # Number of connection attempts and delay between retries in init().
    # RabbitMQ's container healthcheck can pass before the AMQP port is ready,
    # so we retry instead of failing on the first attempt.
    _INIT_RETRIES = 30
    _INIT_RETRY_DELAY = 1  # seconds

    @classmethod
    async def init(cls) -> None:
        """Create and store the RabbitMQ connection and channel.

        Retries with a fixed delay because the broker may be reachable at the
        TCP level but not yet accepting AMQP connections (e.g. right after the
        container healthcheck passes in CI).
        """
        last_error: Exception | None = None
        for attempt in range(1, cls._INIT_RETRIES + 1):
            try:
                cls._connection = await aio_pika.connect_robust(
                    host=settings.rabbitmq_host,
                    port=settings.rabbitmq_port,
                    login=settings.rabbitmq_user,
                    password=settings.rabbitmq_password,
                )
                cls._channel = await cls._connection.channel()
                await cls._channel.set_qos(prefetch_count=1)
                logger.info("rabbitmq connected", extra={"attempt": attempt})
                return
            except Exception as e:
                last_error = e
                logger.warning(
                    "rabbitmq attempt %d/%d failed: %s",
                    attempt,
                    cls._INIT_RETRIES,
                    e,
                )
                if attempt < cls._INIT_RETRIES:
                    await asyncio.sleep(cls._INIT_RETRY_DELAY)

        logger.warning(
            "rabbitmq unavailable after %d retries, continuing without it",
            cls._INIT_RETRIES,
            extra={"error": str(last_error) if last_error else None},
        )
        cls._connection = None
        cls._channel = None

    @classmethod
    async def close(cls) -> None:
        """Close the RabbitMQ connection on shutdown."""
        if cls._channel:
            await cls._channel.close()
            cls._channel = None
        if cls._connection:
            await cls._connection.close()
            cls._connection = None

    @classmethod
    def get_channel(cls) -> AbstractRobustChannel | None:
        """Return the RabbitMQ channel, or None if not initialized."""
        return cls._channel

    @classmethod
    async def open_channel(
        cls, *, prefetch_count: int = 1
    ) -> AbstractRobustChannel | None:
        """Open a dedicated channel on the shared connection (for long-lived consumers)."""
        if cls._connection is None or cls._connection.is_closed:
            return None
        channel = await cls._connection.channel()
        await channel.set_qos(prefetch_count=prefetch_count)
        return channel

    @classmethod
    async def publish(cls, queue_name: str, message: dict) -> bool:
        """Publish a JSON message to a RabbitMQ queue.

        Returns True if the message was published, False if RabbitMQ was
        disconnected or publishing failed.
        """
        channel = cls.get_channel()
        if channel is None or channel.is_closed:
            logger.warning(
                "rabbitmq not connected, skipping publish (queue=%s)",
                queue_name,
                extra={"queue": queue_name, "payload": message},
            )
            return False
        tracer = trace.get_tracer(__name__)
        with tracer.start_as_current_span(
            f"rabbitmq.publish {queue_name}",
            kind=SpanKind.PRODUCER,
        ) as span:
            span.set_attribute("messaging.system", "rabbitmq")
            span.set_attribute("messaging.destination.name", queue_name)
            headers = inject_trace_context()
            try:
                await channel.declare_queue(queue_name, durable=True)
                await channel.default_exchange.publish(
                    aio_pika.Message(
                        body=json.dumps(message).encode(),
                        headers=headers,
                        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    ),
                    routing_key=queue_name,
                )
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(StatusCode.ERROR, str(exc))
                logger.warning(
                    "rabbitmq publish failed (queue=%s): %s",
                    queue_name,
                    exc,
                    extra={"queue": queue_name, "payload": message, "error": str(exc)},
                )
                return False
        logger.debug("published to queue", extra={"queue": queue_name})
        return True

    @classmethod
    async def publish_fanout(cls, exchange_name: str, message: dict) -> None:
        """Broadcast a JSON message to all bound queues via a fanout exchange."""
        channel = cls.get_channel()
        if channel is None:
            logger.warning(
                "rabbitmq not connected, skipping fanout publish (exchange=%s)",
                exchange_name,
            )
            return
        tracer = trace.get_tracer(__name__)
        with tracer.start_as_current_span(
            f"rabbitmq.publish_fanout {exchange_name}",
            kind=SpanKind.PRODUCER,
        ) as span:
            span.set_attribute("messaging.system", "rabbitmq")
            span.set_attribute("messaging.destination.name", exchange_name)
            headers = inject_trace_context()
            exchange = await channel.declare_exchange(
                exchange_name, ExchangeType.FANOUT, durable=True
            )
            await exchange.publish(
                aio_pika.Message(
                    body=json.dumps(message).encode(),
                    headers=headers,
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                ),
                routing_key="",
            )
        logger.debug("published to fanout exchange", extra={"exchange": exchange_name})

    @classmethod
    async def consume(cls, queue_name: str, callback: Callable[[dict], Any]) -> None:
        """Consume messages from a RabbitMQ queue and pass parsed JSON to callback.

        If the channel is not yet connected, attempts to initialize the
        connection first. Keeps retrying the connection until it succeeds so
        the worker does not exit when RabbitMQ is slow to become available.
        """
        while True:
            channel = cls.get_channel()
            if channel is None:
                logger.warning(
                    "rabbitmq not connected, attempting init before consume",
                    extra={"queue": queue_name},
                )
                await cls.init()
                channel = cls.get_channel()
                if channel is None:
                    logger.warning(
                        "rabbitmq still not connected, retrying in 2 seconds",
                        extra={"queue": queue_name},
                    )
                    await asyncio.sleep(2)
                    continue
            break

        queue = await channel.declare_queue(queue_name, durable=True)
        tracer = trace.get_tracer(__name__)

        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                try:
                    payload = json.loads(message.body.decode())
                except Exception as e:
                    logger.error(
                        "invalid json in queue message, rejecting",
                        extra={"queue": queue_name, "error": str(e)},
                    )
                    await message.nack(requeue=False)
                    continue

                parent_ctx = extract_trace_context(getattr(message, "headers", None))
                with tracer.start_as_current_span(
                    f"rabbitmq.consume {queue_name}",
                    context=parent_ctx,
                    kind=SpanKind.CONSUMER,
                ) as span:
                    span.set_attribute("messaging.system", "rabbitmq")
                    span.set_attribute("messaging.destination.name", queue_name)
                    try:
                        result = await callback(payload)
                    except Exception as e:
                        span.record_exception(e)
                        span.set_status(StatusCode.ERROR, str(e))
                        logger.error(
                            "message processing failed, requeuing",
                            extra={"queue": queue_name, "error": str(e)},
                        )
                        await message.nack(requeue=True)
                        continue

                if result is False:
                    await message.nack(requeue=True)
                else:
                    await message.ack()
