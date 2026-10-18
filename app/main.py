from fastapi import FastAPI
from app.routes import user, auth
from app.exceptions.handlers import register_exception_handlers
from app.config import settings

app = FastAPI(debug=settings.environment != "production")
register_exception_handlers(app)


app.include_router(user.router)
app.include_router(auth.router)
