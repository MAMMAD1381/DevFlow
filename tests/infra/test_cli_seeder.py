import pytest
from sqlalchemy.exc import IntegrityError

import app.cli as cli_module
from app.crud import user as user_crud
from app.security.password import hash_password
from tests.conftest import TestSession


async def test_create_admin_is_idempotent_on_duplicate_email(client):
    async with TestSession() as session:
        first = await cli_module.create_admin(
            session,
            email="admin@example.com",
            username="admin_seed",
            password="secret123",
        )
        assert first is not None
        assert first.role == "admin"

        second = await cli_module.create_admin(
            session,
            email="admin@example.com",
            username="admin_seed_2",
            password="secret123",
        )
        assert second is None


async def test_create_admin_reraises_unrelated_username_conflict(client):
    async with TestSession() as session:
        await user_crud.create_user(
            session,
            username="taken_name",
            role="user",
            email="other@example.com",
            phone=None,
            password_hash=hash_password("secret123"),
        )

        with pytest.raises(IntegrityError):
            await cli_module.create_admin(
                session,
                email="newadmin@example.com",
                username="taken_name",
                password="secret123",
            )
