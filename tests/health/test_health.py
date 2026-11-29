from app.config import settings


async def test_health_ready_without_token_returns_401(client):
    resp = await client.get("/health/ready")
    assert resp.status_code == 401


async def test_health_ready_with_wrong_token_returns_401(client):
    resp = await client.get(
        "/health/ready",
        headers={"X-Health-Token": "wrong-token"},
    )
    assert resp.status_code == 401


async def test_health_ready_with_correct_token_returns_200(client):
    resp = await client.get(
        "/health/ready",
        headers={"X-Health-Token": settings.health_check_secret},
    )
    assert resp.status_code == 200


async def test_health_live_without_token_returns_200(client):
    resp = await client.get("/health/live")
    assert resp.status_code == 200


async def test_health_ready_with_non_ascii_token_returns_401():
    import pytest
    from fastapi import HTTPException

    from app.deps.health import verify_health_token

    with pytest.raises(HTTPException) as exc_info:
        verify_health_token("caf\u00e9-token")
    assert exc_info.value.status_code == 401
