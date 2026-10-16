from fastapi import FastAPI
from app.schemas.user import UserCreate
from app.routes import user, auth
from app.exceptions.handlers import register_exception_handlers

app = FastAPI()
register_exception_handlers(app)

@app.get("/{id}")
async def root(test: int, id: int, user: UserCreate):
    return {"message": f"Hello World test:{test}, id{id}, user: {user}"}


app.include_router(user.router)
app.include_router(auth.router)
