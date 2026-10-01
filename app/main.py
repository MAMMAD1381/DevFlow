from fastapi import FastAPI
from app.schemas.user import UserCreate
from app.routes import user, auth
from app.exceptions.auth import InvalidCredentialsError
from fastapi.responses import JSONResponse

app = FastAPI()

@app.exception_handler(InvalidCredentialsError)
async def invalid_credentials_handler(request, exc):
    return JSONResponse(
        status_code=401,
        content={"detail": "Invalid email or password"},
    )

@app.get("/{id}")
async def root(test: int, id: int, user: UserCreate):
    return {"message": f"Hello World test:{test}, id{id}, user: {user}"}


app.include_router(user.router)
app.include_router(auth.router)
