import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL

UNMATCHED_ROUTE = "__unmatched__"


class MetricsMiddleware:
    """Record Prometheus HTTP request counts and durations, including 5xxs."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.monotonic()
        status_code = 500

        async def _send_with_status(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, _send_with_status)
        finally:
            duration = time.monotonic() - start
            route = scope.get("route")
            route_path = (
                getattr(route, "path_template", None)
                or getattr(route, "path", None)
                or UNMATCHED_ROUTE
            )
            method = scope.get("method", "UNKNOWN")

            HTTP_REQUESTS_TOTAL.labels(
                route=route_path,
                method=method,
                status=str(status_code),
            ).inc()

            HTTP_REQUEST_DURATION_SECONDS.labels(
                route=route_path,
                method=method,
            ).observe(duration)
