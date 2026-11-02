# app/cli.py
import asyncio

from app.config import settings
from app.crud import user as user_crud
from app.database import SessionLocal
from app.security.password import hash_password


async def create_admin():
    async with SessionLocal() as db:
        if await user_crud.get_user_by_email(db, email=settings.admin_email):
            print("admin already exists") 
            return
        await user_crud.create_user(
            db, username=settings.admin_username, role="admin",
            email=settings.admin_email, phone=None,
            password_hash=hash_password(settings.admin_password),
        )
        await db.commit()
        print("admin created")

if __name__ == "__main__":
    asyncio.run(create_admin())