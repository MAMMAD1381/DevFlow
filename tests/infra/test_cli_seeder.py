import pytest
from sqlalchemy.exc import IntegrityError

import app.cli as cli_module
from app.crud import user as user_crud
from app.security.password import hash_password
from tests.conftest import TestSession


async def test_create_admin_handles_concurrent_integrity_error(client, monkeypatch):
    async with TestSession() as session:
        await cli_module.create_admin(
            session,
            email="admin@example.com",
            username="admin_seed",
            password="secret123",
        )

        original_get = user_crud.get_user_by_email
        calls = 0

        async def _racy_get(db, email: str):
            nonlocal calls
            calls += 1
            if calls == 1:
                return None
            return await original_get(db, email=email)

        monkeypatch.setattr(user_crud, "get_user_by_email", _racy_get)

        result = await cli_module.create_admin(
            session,
            email="admin@example.com",
            username="admin_seed",
            password="secret123",
        )
        assert result is None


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