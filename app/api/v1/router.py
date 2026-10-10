"""API v1 route aggregation."""

from fastapi import APIRouter

from app.api.v1 import auth, health, reviews, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(reviews.router)
api_router.include_router(health.router)
