from fastapi import APIRouter, Depends
from app.schemas.user import UserCreate, UserLogin, UserResponse
from typing import Annotated
from app.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.service import user

router = APIRouter(prefix="/auth", tags=["user"])


@router.post("/signup", response_model=UserResponse)
async def signup(
    user_details: Annotated[UserCreate, "user details"],
    db: AsyncSession = Depends(get_db),
):
    return await user.signup(db, user_details)


@router.post("/login", response_model=UserResponse)
async def login(
    user_credentials: Annotated[UserLogin, "user credentials"],
    db: AsyncSession = Depends(get_db),
):
    return await user.login(db, user_credentials)
