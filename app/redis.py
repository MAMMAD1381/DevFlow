# app/redis.py
import logging

from redis.asyncio import Redis

from app.config import settings

logger = logging.getLogger(__name__)

_redis_state: dict[str, Redis | None] = {"client": None}


async def init_redis() -> None:
    """Create and store the shared Redis client."""
    _redis_state["client"] = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        decode_responses=True,
    )
    try:
        await _redis_state["client"].ping()
        logger.info(
            "redis connected",
            extra={"redis_host": settings.redis_host, "redis_port": settings.redis_port},
        )
    except Exception:
        logger.warning(
            "redis connection failed — rate limiting will fall back to disabled",
            exc_info=True,
        )
        _redis_state["client"] = None


async def close_redis() -> None:
    """Close the Redis client on shutdown."""
    if _redis_state["client"] is not None:
        await _redis_state["client"].close()
        _redis_state["client"] = None
        logger.info("redis disconnected")


def get_redis() -> Redis | None:
    """Return the Redis client, or None if it is not initialized."""
    return _redis_state["client"]