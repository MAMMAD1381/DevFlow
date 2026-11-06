from fastapi import FastAPI

from app.routes import admin, auth, health, metrics, notification, user, word


def include_routers(app: FastAPI) -> None:
    """Include all application routers."""
    app.include_router(user.router)
    app.include_router(auth.router)
    app.include_router(word.router)
    app.include_router(health.router)
    app.include_router(admin.router)
    app.include_router(metrics.router)
    app.include_router(notification.router)
