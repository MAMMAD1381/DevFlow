from fastapi import APIRouter, Depends
from typing import Annotated
from app.models.user import User
from app.schemas.user import UserUpdate, UserResponse
from app.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.deps.auth import get_current_user
from app.service import user



router = APIRouter(prefix="/users", tags=["user"])


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)):
    return current_user

@router.patch("/me", response_model=UserResponse)
async def update_user(update_info: Annotated[UserUpdate, "user details"], 
                      current_user: User = Depends(get_current_user), 
                      db: AsyncSession = Depends(get_db)):
    return await user.update_user(db, update_info, current_user)

@router.delete("/me", status_code=204)
async def delete_user( current_user: User = Depends(get_current_user), 
                      db: AsyncSession = Depends(get_db)):
    await user.delete_user(db, current_user)

