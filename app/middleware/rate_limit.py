import time
from collections import defaultdict
from collections.abc import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    _instance: RateLimitMiddleware | None = None

    def __init__(self, app: Callable):
        super().__init__(app)
        self._clients: dict[str, list[float]] = defaultdict(list)
        RateLimitMiddleware._instance = self 

    def _get_client_ip(self, request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def _is_exempt(self, path: str) -> bool:
        return path.startswith("/health")

    def _is_auth(self, path: str) -> bool:
        return path.startswith("/auth")

    def _check_limit(self, client_ip: str, path: str) -> tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        now = time.time()
        timestamps = self._clients[client_ip]

        # Remove timestamps outside the window
        if self._is_auth(path):
            window = settings.rate_limit_auth_window
            limit = settings.rate_limit_auth_requests
        else:
            window = settings.rate_limit_api_window
            limit = settings.rate_limit_api_requests

        cutoff = now - window
        timestamps[:] = [t for t in timestamps if t > cutoff]

        if len(timestamps) >= limit:
            retry_after = int(window - (now - timestamps[0])) + 1
            return False, max(retry_after, 1)

        timestamps.append(now)
        return True, 0

    def clear(self):
        self._clients.clear()


    async def dispatch(self, request: Request, call_next):
        if not settings.rate_limit_enabled or self._is_exempt(request.url.path):
            return await call_next(request)

        client_ip = self._get_client_ip(request)
        allowed, retry_after = self._check_limit(client_ip, request.url.path)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "rate limit exceeded"},
                headers={"Retry-After": str(retry_after)},
            )

        response = await call_next(request)
        return response
