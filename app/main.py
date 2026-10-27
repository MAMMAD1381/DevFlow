from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.exceptions.handlers import register_exception_handlers
from app.logging import setup_logging
from app.middleware.body_size import LimitBodySizeMiddleware
from app.middleware.proxy_headers import ProxyHeadersMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_id import RequestIdMiddleware
from app.routes import admin, auth, health, user, word

setup_logging()
app = FastAPI(debug=settings.environment != "production")
app.add_middleware(RequestIdMiddleware)
app.add_middleware(ProxyHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(LimitBodySizeMiddleware, max_size=1_048_576)  # 1 MB
app.add_middleware(
    CORSMiddleware, 
    allow_origins = list(settings.cors_origins.split(',')), 
    allow_credentials=True, 
    allow_methods=["*"], 
    allow_headers=["*"]
)
register_exception_handlers(app)


app.include_router(user.router)
app.include_router(auth.router)
app.include_router(word.router)
app.include_router(health.router)
app.include_router(admin.router)
