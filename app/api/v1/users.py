"""User endpoints."""

from typing import Annotated

from fastapi import APIRouter, Path, status

from app.models.user import User
from app.schemas.user import MessageResponse, UserResponse, UserUpdate
from app.security.dependencies import CurrentUser, DbSession
from app.services import user as user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Return the authenticated user",
)
async def read_me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update the authenticated user",
)
async def update_me(
    payload: UserUpdate,
    db: DbSession,
    user: CurrentUser,
) -> UserResponse:
    updated: User = await user_service.update_user(db, user, payload)
    return UserResponse.model_validate(updated)


@router.delete(
    "/me",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete the authenticated user",
)
async def delete_me(db: DbSession, user: CurrentUser) -> MessageResponse:
    await user_service.delete_user(db, user)
    return MessageResponse(detail="Account deleted.")


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    summary="Fetch a user by id",
)
async def read_user(
    user_id: Annotated[int, Path(description="User id", ge=1)],
    db: DbSession,
) -> UserResponse:
    user = await user_service.get_user(db, user_id)
    return UserResponse.model_validate(user)
