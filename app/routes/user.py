from fastapi import APIRouter


# Method	Endpoint	Purpose
# POST	/auth/signup	Create an account
# POST	/auth/login	Authenticate user
# GET	/users/me	Get currently logged-in user
# GET	/users/{user_id}	Get a specific user
# GET	/users	Get/list users
# PATCH	/users/me	Update current user's information
# DELETE	/users/me	Delete current user's account


router = APIRouter(prefix="/user", tags=["user"])


@router.get("/")
async def get_user():
    return {"message": "get user"}
