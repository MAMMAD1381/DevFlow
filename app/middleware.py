"""Request-scoped middleware."""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.logging import get_logger, request_id_var

logger = get_logger("app.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach a request id to the log context and emit one access line.

    A client-supplied ``X-Request-ID`` is honoured so a trace id set at the
    edge (nginx, gateway) survives all the way into application logs.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("x-request-id") or _new_request_id()
        token = request_id_var.set(request_id)
        request.state.request_id = request_id

        try:
            response = await call_next(request)
        except Exception:
            # Logged here too, because the response never gets a chance to.
            logger.exception(
                "request_failed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                },
            )
            request_id_var.reset(token)
            raise

        request_id_var.reset(token)
        response.headers["X-Request-ID"] = request_id

        logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "client": request.client.host if request.client else None,
            },
        )
        return response


def _new_request_id() -> str:
    from uuid import uuid4

    return uuid4().hex


# Paths that must stay reachable over plain HTTP so infrastructure probes
# work. Kept in sync with the real routes by
# tests/test_middleware.py::test_probe_paths_match_registered_routes.
PROBE_PATHS = frozenset({"/api/v1/health", "/api/v1/health/ready"})


def _is_probe_path(path: str) -> bool:
    return path in PROBE_PATHS


class HTTPSRedirectMiddleware(BaseHTTPMiddleware):
    """Force HTTPS when running in production behind a TLS-terminating proxy."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if settings.is_production and _is_probe_path(request.url.path):
            # Probes usually speak plain HTTP; redirecting them breaks the check.
            return await call_next(request)

        forwarded_proto = request.headers.get("x-forwarded-proto")
        if settings.is_production and forwarded_proto == "http":
            from starlette.responses import RedirectResponse

            url = request.url.replace(scheme="https", port=None)
            return RedirectResponse(url, status_code=307)

        return await call_next(request)
