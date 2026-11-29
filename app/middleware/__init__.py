from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.middleware.body_size import LimitBodySizeMiddleware
from app.middleware.metrics import MetricsMiddleware
from app.middleware.proxy_headers import ProxyHeadersMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_id import RequestIdMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware


def setup_middleware(app: FastAPI) -> None:
    """Register all HTTP middleware (last added runs outermost/first)."""
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(LimitBodySizeMiddleware, max_size=settings.max_request_body_size)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins.split(",")),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(ProxyHeadersMiddleware)
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
