# app/cli.py
import asyncio
import sys

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.config import settings
from app.database import SessionLocal
from app.models.user import User
from app.security.password import hash_password


async def create_admin(db, email: str, username: str, password: str):
    """Create an admin user if one with this email does not already exist.

    Uses PostgreSQL INSERT ... ON CONFLICT (email) DO NOTHING so concurrent
    app startups race safely without failing on duplicate email, while still
    raising on unrelated constraint conflicts (such as username).
    """
    stmt = (
        pg_insert(User)
        .values(
            username=username,
            role="admin",
            email=email,
            email_verified=True,
            phone=None,
            password_hash=hash_password(password),
        )
        .on_conflict_do_nothing(index_elements=["email"])
        .returning(User)
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    await db.commit()
    if user is None:
        print("admin already exists")
        return None

    print("admin created")
    return user


if __name__ == "__main__":
    email = settings.seeder_admin_email
    username = settings.seeder_admin_username
    password = settings.seeder_admin_password

    if not email or not username or not password:
        print(
            "Error: SEEDER_ADMIN_EMAIL, SEEDER_ADMIN_USERNAME, and SEEDER_ADMIN_PASSWORD must be set",
            file=sys.stderr,
        )
        sys.exit(1)

    async def _run(admin_email: str, admin_username: str, admin_password: str) -> None:
        async with SessionLocal() as db:
            await create_admin(
                db,
                email=admin_email,
                username=admin_username,
                password=admin_password,
            )

    asyncio.run(_run(email, username, password))
