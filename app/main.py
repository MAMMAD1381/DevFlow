from fastapi import FastAPI
from app.schemas.user import UserCreate
from app.routes import user, auth
from app.exceptions.handlers import register_exception_handlers

app = FastAPI()
register_exception_handlers(app)


app.include_router(user.router)
app.include_router(auth.router)
