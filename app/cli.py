# app/cli.py
import asyncio
import sys

from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.crud import user as user_crud
from app.database import SessionLocal
from app.security.password import hash_password


async def create_admin(db, email: str, username: str, password: str):
    """Create an admin user if one with this email does not already exist.

    Safe when multiple app instances start concurrently: catches IntegrityError,
    rolls back, and checks whether another instance already seeded this email.
    """
    if await user_crud.get_user_by_email(db, email=email):
        print("admin already exists")
        return None

    try:
        user = await user_crud.create_user(
            db,
            username=username,
            role="admin",
            email=email,
            phone=None,
            password_hash=hash_password(password),
        )
    except IntegrityError:
        await db.rollback()
        if await user_crud.get_user_by_email(db, email=email):
            print("admin already exists")
            return None
        raise

    print("admin created")
    return user


if __name__ == "__main__":
    email = settings.seeder_admin_email
    username = settings.seeder_admin_username
    password = settings.seeder_admin_password

    if not all([email, username, password]):
        print(
            "Error: SEEDER_ADMIN_EMAIL, SEEDER_ADMIN_USERNAME, and SEEDER_ADMIN_PASSWORD must be set",
            file=sys.stderr,
        )
        sys.exit(1)

    async def _run():
        async with SessionLocal() as db:
            await create_admin(db, email=email, username=username, password=password)

    asyncio.run(_run())
