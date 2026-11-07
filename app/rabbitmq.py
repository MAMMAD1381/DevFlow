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
        cls._connection = await aio_pika.connect_robust(
            host=settings.rabbitmq_host,
            port=settings.rabbitmq_port,
            login=settings.rabbitmq_user,
            password=settings.rabbitmq_password,
        )
        cls._channel = await cls._connection.channel()
        await cls._channel.set_qos(prefetch_count=1)
        logger.info("rabbitmq connected")

    @classmethod
    async def close(cls) -> None:
        """Close the RabbitMQ connection on shutdown."""
        if cls._channel:
            await cls._channel.close()
            cls._channel = None
        if cls._connection:
            await cls._connection.close()
            cls._connection = None
        logger.info("rabbitmq disconnected")

    @classmethod
    def get_channel(cls) -> AbstractRobustChannel:
        """Return the RabbitMQ channel, or raise if not initialized."""
        if cls._channel is None:
            raise RuntimeError("RabbitMQ not initialized. Call init_rabbitmq() first.")
        return cls._channel

    @classmethod
    async def publish(cls, queue_name: str, message: dict) -> None:
        """Publish a JSON message to a RabbitMQ queue."""
        channel = cls.get_channel()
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
