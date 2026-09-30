from fastapi import APIRouter
from app.schemas import user
from typing import Annotated


router = APIRouter(prefix="/auth", tags=["user"])


@router.post("/signup")
async def signup(user_details: Annotated[user.UserCreate, "user details"]):
    return {"message": f"{user_details}"}


@router.post("/login")
async def login(user_credentials: Annotated[user.UserLogin, "user credentials"]):
    return {"message": "user login"}
