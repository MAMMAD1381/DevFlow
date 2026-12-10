from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps.auth import get_admin_user
from app.models.user import User
from app.schemas.user import UserResponse
from app.service import admin as admin_service

PG_INT32_MAX = 2_147_483_647

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[UserResponse])
async def get_users(
    admin_user: Annotated[User, Depends(get_admin_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    offset: Annotated[int, Query(ge=0, le=PG_INT32_MAX), "offset"] = 0,
    limit: Annotated[int, Query(ge=1, le=100), "limit"] = 20,
):
    return await admin_service.get_users(db, admin_user, offset, limit)
