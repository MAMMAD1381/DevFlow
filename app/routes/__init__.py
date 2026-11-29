from fastapi import FastAPI

from app.routes import admin, auth, health, metrics, notification, user, word

API_V1_PREFIX = "/api/v1"


def include_routers(app: FastAPI) -> None:
    """Include all application routers."""
    app.include_router(user.router, prefix=API_V1_PREFIX)
    app.include_router(auth.router, prefix=API_V1_PREFIX)
    app.include_router(word.router, prefix=API_V1_PREFIX)
    app.include_router(admin.router, prefix=API_V1_PREFIX)
    app.include_router(health.router)
    app.include_router(metrics.router)
    app.include_router(notification.router)
