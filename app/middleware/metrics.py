import time

from starlette.middleware.base import BaseHTTPMiddleware

from app.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        start = time.time()
        response = await call_next(request)
        duration = time.time() - start

        route = request.scope.get("route")
        route_path = getattr(route, "path_template", None) or request.url.path

        HTTP_REQUESTS_TOTAL.labels(
            route=route_path,
            method=request.method,
            status=str(response.status_code),
        ).inc()

        HTTP_REQUEST_DURATION_SECONDS.labels(
            route=route_path,
            method=request.method,
        ).observe(duration)

        return response