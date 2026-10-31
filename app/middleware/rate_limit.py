from collections.abc import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.redis import get_redis


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Callable):
        super().__init__(app)

    def _get_client_ip(self, request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def _is_exempt(self, path: str) -> bool:
        return path.startswith("/health")

    def _is_auth(self, path: str) -> bool:
        return path.startswith("/auth")

    def _redis_key(self, client_ip: str, path: str) -> str:
        if self._is_auth(path):
            return f"rl:auth:{client_ip}"
        return f"rl:api:{client_ip}"

    def _window(self, path: str) -> int:
        return settings.rate_limit_auth_window if self._is_auth(path) else settings.rate_limit_api_window

    def _limit(self, path: str) -> int:
        return settings.rate_limit_auth_requests if self._is_auth(path) else settings.rate_limit_api_requests

    async def _check_limit_redis(self, client_ip: str, path: str) -> tuple[bool, int]:
        """Sliding window rate limit using Redis sorted sets.

        Returns (allowed, retry_after_seconds).
        """
        redis = get_redis()
        if redis is None:
            # Redis unavailable -- allow the request rather than blocking traffic
            return True, 0

        import time as _time

        now = _time.time()
        key = self._redis_key(client_ip, path)
        window = self._window(path)
        limit = self._limit(path)

        # Remove timestamps outside the window
        cutoff = now - window
        await redis.zremrangebyscore(key, 0, cutoff)

        count = await redis.zcard(key)

        if count >= limit:
            # Retry after the oldest entry expires
            oldest = await redis.zrange(key, 0, 0, withscores=True)
            if oldest:
                retry_after = int(window - (now - oldest[0][1])) + 1
            else:
                retry_after = window
            return False, max(retry_after, 1)

        # Add current timestamp
        await redis.zadd(key, {str(now): now})
        # Set expiry so the key cleans itself up
        await redis.expire(key, window + 1)

        return True, 0

    async def dispatch(self, request: Request, call_next):
        if not settings.rate_limit_enabled or self._is_exempt(request.url.path):
            return await call_next(request)

        client_ip = self._get_client_ip(request)
        allowed, retry_after = await self._check_limit_redis(client_ip, request.url.path)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "rate limit exceeded"},
                headers={"Retry-After": str(retry_after)},
            )

        response = await call_next(request)
        return response
