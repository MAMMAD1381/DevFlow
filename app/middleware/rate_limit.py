import logging
import time
from collections.abc import Callable
from uuid import uuid4

from fastapi import Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.redis import ensure_redis

logger = logging.getLogger(__name__)

_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

local cutoff = now - window
redis.call("ZREMRANGEBYSCORE", key, 0, cutoff)
local count = redis.call("ZCARD", key)

if count >= limit then
    local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")
    local retry_after = window
    if #oldest >= 2 then
        retry_after = math.floor(window - (now - tonumber(oldest[2]))) + 1
    end
    if retry_after < 1 then
        retry_after = 1
    end
    return {0, retry_after}
end

redis.call("ZADD", key, now, member)
redis.call("EXPIRE", key, window + 1)
return {1, 0}
"""


async def check_sliding_window_limit(
    key: str,
    *,
    limit: int,
    window: int,
) -> tuple[bool | None, int]:
    """Sliding window rate limit using Redis sorted sets.

    Returns (allowed, retry_after_seconds) where allowed=None means the
    rate limiter backend is unavailable and fail-closed policy is active.
    """
    redis = await ensure_redis()
    if redis is None:
        logger.warning("redis unavailable during rate limit check")
        return (True, 0) if settings.rate_limit_fail_open else (None, 0)

    now = time.time()
    member = f"{now}:{uuid4().hex}"

    try:
        if hasattr(redis, "eval"):
            allowed_int, retry_after = await redis.eval(
                _SLIDING_WINDOW_LUA,
                1,
                key,
                str(now),
                str(window),
                str(limit),
                member,
            )
            return bool(int(allowed_int)), int(retry_after)

        cutoff = now - window
        await redis.zremrangebyscore(key, 0, cutoff)
        count = await redis.zcard(key)

        if count >= limit:
            oldest = await redis.zrange(key, 0, 0, withscores=True)
            if oldest:
                retry_after = int(window - (now - float(oldest[0][1]))) + 1
            else:
                retry_after = window
            return False, max(retry_after, 1)

        await redis.zadd(key, {member: now})
        await redis.expire(key, window + 1)
        return True, 0
    except RedisError as exc:
        logger.warning(
            "redis error during rate limit check",
            extra={"error": str(exc)},
        )
        return (True, 0) if settings.rate_limit_fail_open else (None, 0)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Callable):
        super().__init__(app)

    def _get_client_ip(self, request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def _is_exempt(self, path: str) -> bool:
        return path.startswith("/health")

    def _is_auth(self, path: str) -> bool:
        return path.startswith("/api/v1/auth")

    def _redis_key(self, client_ip: str, path: str) -> str:
        if self._is_auth(path):
            return f"rl:auth:{client_ip}"
        return f"rl:api:{client_ip}"

    def _window(self, path: str) -> int:
        if self._is_auth(path):
            return settings.rate_limit_auth_window
        return settings.rate_limit_api_window

    def _limit(self, path: str) -> int:
        if self._is_auth(path):
            return settings.rate_limit_auth_requests
        return settings.rate_limit_api_requests

    async def _check_limit_redis(
        self, client_ip: str, path: str
    ) -> tuple[bool | None, int]:
        """Sliding window rate limit using Redis sorted sets.

        Returns (allowed, retry_after_seconds) where allowed=None means the
        rate limiter backend is unavailable and fail-closed policy is active.
        """
        redis = await ensure_redis()
        if redis is None:
            logger.warning("redis unavailable during rate limit check")
            return (True, 0) if settings.rate_limit_fail_open else (None, 0)

        now = time.time()
        key = self._redis_key(client_ip, path)
        window = self._window(path)
        limit = self._limit(path)
        member = f"{now}:{uuid4().hex}"

        try:
            if hasattr(redis, "eval"):
                allowed_int, retry_after = await redis.eval(
                    _SLIDING_WINDOW_LUA,
                    1,
                    key,
                    str(now),
                    str(window),
                    str(limit),
                    member,
                )
                return bool(int(allowed_int)), int(retry_after)

            cutoff = now - window
            await redis.zremrangebyscore(key, 0, cutoff)
            count = await redis.zcard(key)

            if count >= limit:
                oldest = await redis.zrange(key, 0, 0, withscores=True)
                if oldest:
                    retry_after = int(window - (now - float(oldest[0][1]))) + 1
                else:
                    retry_after = window
                return False, max(retry_after, 1)

            await redis.zadd(key, {member: now})
            await redis.expire(key, window + 1)
            return True, 0
        except RedisError as exc:
            logger.warning(
                "redis error during rate limit check",
                extra={"error": str(exc)},
            )
            return (True, 0) if settings.rate_limit_fail_open else (None, 0)

    async def dispatch(self, request: Request, call_next):
        if not settings.rate_limit_enabled or self._is_exempt(request.url.path):
            return await call_next(request)

        client_ip = self._get_client_ip(request)
        allowed, retry_after = await self._check_limit_redis(
            client_ip, request.url.path
        )

        if allowed is None:
            return JSONResponse(
                status_code=503,
                content={"detail": "rate limiter unavailable"},
            )

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "rate limit exceeded"},
                headers={"Retry-After": str(retry_after)},
            )

        return await call_next(request)
