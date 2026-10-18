from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps.auth import get_current_user
from app.models.user import User
from app.schemas.user import UserResponse, UserUpdate
from app.service import user

router = APIRouter(prefix="/users", tags=["user"])


@router.get("/me", response_model=UserResponse)
async def me(current_user: Annotated[User, Depends(get_current_user)]):
    return current_user

@router.patch("/me", response_model=UserResponse)
async def update_me(update_info: Annotated[UserUpdate, "user details"], 
                      current_user: Annotated[User, Depends(get_current_user)], 
                      db: Annotated[AsyncSession, Depends(get_db)]):
    return await user.update_user(db, update_info, current_user)

@router.delete("/me", status_code=204)
async def delete_me( current_user: Annotated[User, Depends(get_current_user)], 
                      db: Annotated[AsyncSession, Depends(get_db)]):
    await user.delete_user(db, current_user)

