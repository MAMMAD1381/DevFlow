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

# NOTE: This middleware uses request.client.host to identify clients.
# When running behind nginx (or any reverse proxy), request.client.host
# will be the proxy's internal IP, not the real client's IP. All clients
# behind the same proxy will share one rate-limit counter.
#
# For production behind nginx, either:
#   - Trust X-Forwarded-For and parse the first IP (requires validating
#     that only nginx can reach the app directly), or
#   - Accept per-proxy rate limiting (all clients behind one nginx share
#     a single counter).
