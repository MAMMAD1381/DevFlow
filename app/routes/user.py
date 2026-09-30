from fastapi import APIRouter
from typing import Annotated
from app.schemas import user

# Method	Endpoint	Purpose
# POST	/auth/signup	Create an account
# POST	/auth/login	Authenticate user
# GET	/users/me	Get currently logged-in user
# GET	/users/{user_id}	Get a specific user
# GET	/users	Get/list users
# PATCH	/users/me	Update current user's information
# DELETE	/users/me	Delete current user's account


router = APIRouter(prefix="/users", tags=["user"])


@router.get("/me")
async def get_current_user():
    return {"message": "get current user"}


@router.get("/{user_id}")
async def get_current_user(user_id: Annotated[int, "user id"]):
    return {"message": f"get user with id {id}"}


@router.get("/")
async def get_all_users():
    return {"message": "get all users"}


@router.patch("/me")
async def update_user(update_info: user.UserUpdate):
    return {"message": f"user getting updated with {update_info}"}


@router.delete("/me")
async def delete_user():
    return {"message": "deleting user"}
