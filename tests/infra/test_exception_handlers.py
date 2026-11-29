from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import IntegrityError

from app.exceptions.handlers import register_exception_handlers


class _FakeOrigError(Exception):
    def __init__(self, sqlstate: str):
        self.sqlstate = sqlstate


def _build_test_app() -> FastAPI:
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/unique-error")
    async def raise_unique():
        raise IntegrityError("INSERT ...", {}, _FakeOrigError("23505"))

    @test_app.get("/not-null-error")
    async def raise_not_null():
        raise IntegrityError("INSERT ...", {}, _FakeOrigError("23502"))

    return test_app


async def test_integrity_error_unique_violation_returns_409():
    test_app = _build_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=test_app, raise_app_exceptions=False),
        base_url="http://test",
    ) as ac:
        resp = await ac.get("/unique-error")

    assert resp.status_code == 409
    assert resp.json() == {"detail": "resource already exists"}


async def test_integrity_error_non_unique_returns_500():
    test_app = _build_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=test_app, raise_app_exceptions=False),
        base_url="http://test",
    ) as ac:
        resp = await ac.get("/not-null-error")

    assert resp.status_code == 500
    assert resp.json() == {"detail": "internal server error"}
