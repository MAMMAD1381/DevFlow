import json
import logging
from collections.abc import Callable
from typing import Any

import aio_pika
from aio_pika.abc import AbstractRobustChannel, AbstractRobustConnection

from app.config import settings

logger = logging.getLogger(__name__)


class RabbitMQ:
    _connection: AbstractRobustConnection | None = None
    _channel: AbstractRobustChannel | None = None

    @classmethod
    async def init(cls) -> None:
        """Create and store the RabbitMQ connection and channel."""
        try:
            cls._connection = await aio_pika.connect_robust(
                host=settings.rabbitmq_host,
                port=settings.rabbitmq_port,
                login=settings.rabbitmq_user,
                password=settings.rabbitmq_password,
            )
            cls._channel = await cls._connection.channel()
            await cls._channel.set_qos(prefetch_count=1)
            logger.info("rabbitmq connected")
        except Exception as e:
            logger.warning("rabbitmq unavailable, continuing without it", extra={"error": str(e)})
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
    async def publish(cls, queue_name: str, message: dict) -> None:
        """Publish a JSON message to a RabbitMQ queue. Skips if not connected."""
        channel = cls.get_channel()
        if channel is None:
            logger.debug("rabbitmq not connected, skipping publish", extra={"queue": queue_name})
            return
        await channel.declare_queue(queue_name, durable=True)
        await channel.default_exchange.publish(
            aio_pika.Message(
                body=json.dumps(message).encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=queue_name,
        )
        logger.debug("published to queue", extra={"queue": queue_name})

    @classmethod
    async def consume(cls, queue_name: str, callback: Callable[[dict], Any]) -> None:
        """Consume messages from a RabbitMQ queue and pass parsed JSON to callback."""
        channel = cls.get_channel()
        if channel is None:
            logger.warning("rabbitmq not connected, cannot consume", extra={"queue": queue_name})
            return
        queue = await channel.declare_queue(queue_name, durable=True)

        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                async with message.process():
                    try:
                        payload = json.loads(message.body.decode())
                        await callback(payload)
                    except Exception as e:
                        logger.error("message processing failed", extra={"error": str(e)})
                        # Don't ack - message will be requeued
