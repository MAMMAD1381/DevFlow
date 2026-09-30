from fastapi import APIRouter, Depends
from typing import Annotated
from app.schemas import user
from app.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession



router = APIRouter(prefix="/users", tags=["user"])


@router.get("/me")
async def get_current_user(db: AsyncSession = Depends(get_db)):
    return {"message": "get current user"}


@router.get("/{user_id}")
async def get_current_user(user_id: Annotated[int, "user id"], db: AsyncSession = Depends(get_db)):
    return {"message": f"get user with id {id}"}


@router.get("/")
async def get_all_users(db: AsyncSession = Depends(get_db)):
    return {"message": "get all users"}


@router.patch("/me")
async def update_user(update_info: user.UserUpdate, db: AsyncSession = Depends(get_db)):
    return {"message": f"user getting updated with {update_info}"}


@router.delete("/me")
async def delete_user(db: AsyncSession = Depends(get_db)):
    return {"message": "deleting user"}
