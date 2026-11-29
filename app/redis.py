# app/redis.py
import logging
import time

from redis.asyncio import Redis

from app.config import settings

logger = logging.getLogger(__name__)

_redis_state: dict[str, Redis | None] = {"client": None}
_RECONNECT_COOLDOWN_SECONDS = 5.0
_reconnect_state: dict[str, float] = {"last_attempt": -_RECONNECT_COOLDOWN_SECONDS}


async def init_redis() -> None:
    """Create and store the shared Redis client."""
    client = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        decode_responses=True,
        socket_connect_timeout=1.0,
        socket_timeout=1.0,
    )
    try:
        await client.ping()
        _redis_state["client"] = client
        logger.info(
            "redis connected",
            extra={
                "redis_host": settings.redis_host,
                "redis_port": settings.redis_port,
            },
        )
    except Exception:
        await client.close()
        logger.warning(
            "redis connection failed — rate limiting will fall back",
            exc_info=True,
        )
        _redis_state["client"] = None


async def ensure_redis() -> Redis | None:
    """Return the Redis client, retrying initialization at most every few seconds."""
    if _redis_state["client"] is not None:
        return _redis_state["client"]

    now = time.monotonic()
    if now - _reconnect_state["last_attempt"] >= _RECONNECT_COOLDOWN_SECONDS:
        _reconnect_state["last_attempt"] = now
        await init_redis()

    return _redis_state["client"]


async def close_redis() -> None:
    """Close the Redis client on shutdown."""
    if _redis_state["client"] is not None:
        await _redis_state["client"].close()
        _redis_state["client"] = None
        logger.info("redis disconnected")


def get_redis() -> Redis | None:
    """Return the Redis client, or None if it is not initialized."""
    return _redis_state["client"]
