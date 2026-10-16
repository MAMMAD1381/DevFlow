from fastapi import APIRouter, Depends
from app.deps.auth import get_current_user
from app.models.user import User
from app.schemas.token_schema import TokenResponse
from app.schemas.user import UserCreate, UserLogin, UserResponse
from typing import Annotated
from app.database import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.service import user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=TokenResponse)
async def signup(
    user_details: Annotated[UserCreate, "user details"],
    db: AsyncSession = Depends(get_db),
):
    return await user.signup(db, user_details)


@router.post("/login", response_model=TokenResponse)
async def login(
    user_credentials: Annotated[UserLogin, "user credentials"],
    db: AsyncSession = Depends(get_db),
):
    return await user.login(db, user_credentials)

@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user)):
    return current_user
