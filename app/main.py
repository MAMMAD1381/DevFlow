from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.config import settings
from app.exceptions.handlers import register_exception_handlers
from app.logging import setup_logging
from app.middleware.request_id import RequestIdMiddleware
from app.routes import auth, health, user, word


class ProxyHeadersMiddleware(BaseHTTPMiddleware):
    """Trust X-Forwarded-Proto from the reverse proxy so the app knows the
    original request scheme (http vs https) behind TLS termination."""

    async def dispatch(self, request: Request, call_next):
        proto = request.headers.get("x-forwarded-proto")
        if proto:
            request.scope["scheme"] = proto
        return await call_next(request)

setup_logging()
app = FastAPI(debug=settings.environment != "production")
app.add_middleware(RequestIdMiddleware)
app.add_middleware(ProxyHeadersMiddleware)
register_exception_handlers(app)


app.include_router(user.router)
app.include_router(auth.router)
app.include_router(word.router)
app.include_router(health.router)
