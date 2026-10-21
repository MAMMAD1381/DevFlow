from fastapi import FastAPI

from app.config import settings
from app.exceptions.handlers import register_exception_handlers
from app.routes import auth, health, user, word

app = FastAPI(debug=settings.environment != "production")
register_exception_handlers(app)


app.include_router(user.router)
app.include_router(auth.router)
app.include_router(word.router)
app.include_router(health.router)
