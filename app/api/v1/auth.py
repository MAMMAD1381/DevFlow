"""Authentication endpoints."""

from fastapi import APIRouter, status

from app.schemas.user import (
    MessageResponse,
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.security.dependencies import CurrentUser, DbSession
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
)
async def signup(payload: UserCreate, db: DbSession) -> UserResponse:
    user = await auth_service.signup(db, payload)
    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Exchange credentials for an access/refresh token pair",
)
async def login(payload: UserLogin, db: DbSession) -> TokenResponse:
    return await auth_service.login(db, payload)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate a refresh token for a new token pair",
)
async def refresh(payload: RefreshRequest, db: DbSession) -> TokenResponse:
    return await auth_service.refresh_access_token(db, payload.refresh_token)


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke the supplied refresh token",
)
async def logout(payload: RefreshRequest, db: DbSession) -> MessageResponse:
    await auth_service.logout(db, payload.refresh_token)
    return MessageResponse(detail="Logged out.")


@router.post(
    "/logout-all",
    response_model=MessageResponse,
    summary="Revoke every refresh token for the current user",
)
async def logout_all(
    db: DbSession,
    user: CurrentUser,
) -> MessageResponse:
    count = await auth_service.logout_everywhere(db, user)
    return MessageResponse(detail=f"Revoked {count} session(s).")
