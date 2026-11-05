# app/cli.py
import asyncio
import os
import sys

from app.crud import user as user_crud
from app.database import SessionLocal
from app.security.password import hash_password


async def create_admin(db, email: str, username: str, password: str):
    """Create an admin user if one with this email does not already exist.

    Returns the created user, or None if the admin already exists."""
    if await user_crud.get_user_by_email(db, email=email):
        print("admin already exists")
        return None
    user = await user_crud.create_user(
        db,
        username=username,
        role="admin",
        email=email,
        phone=None,
        password_hash=hash_password(password),
    )
    await db.commit()
    await db.refresh(user)
    print("admin created")
    return user


if __name__ == "__main__":
    email = os.environ.get("SEEDER_ADMIN_EMAIL")
    username = os.environ.get("SEEDER_ADMIN_USERNAME")
    password = os.environ.get("SEEDER_ADMIN_PASSWORD")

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
