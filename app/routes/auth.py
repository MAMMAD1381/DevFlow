from fastapi import APIRouter
from app.schemas import user
from typing import Annotated

router = APIRouter(prefix="/auth", tags=["user"])

# Method	Endpoint	Purpose
# POST	/auth/signup	Create an account
# POST	/auth/login	Authenticate user
# GET	/users/me	Get currently logged-in user
# GET	/users/{user_id}	Get a specific user
# GET	/users	Get/list users
# PATCH	/users/me	Update current user's information
# DELETE	/users/me	Delete current user's account


@router.post("/signup")
async def signup(user_details: Annotated[user.UserCreate, "user details"]):
    return {"message": f"{user_details}"}


@router.post("/login")
async def login(user_credentials: Annotated[user.UserLogin, "user credentials"]):
    return {"message": "user login"}
