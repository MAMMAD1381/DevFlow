from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request


class ProxyHeadersMiddleware(BaseHTTPMiddleware):
    """Trust X-Forwarded-Proto from the reverse proxy so the app knows the
    original request scheme (http vs https) behind TLS termination."""

    async def dispatch(self, request: Request, call_next):
        proto = request.headers.get("x-forwarded-proto")
        if proto:
            request.scope["scheme"] = proto
        return await call_next(request)