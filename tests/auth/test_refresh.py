from datetime import UTC, datetime, timedelta

from app.crud.refresh_token import get_refresh_token_by_hash
from app.security.jwt import hash_refresh_token
from tests.conftest import USER_PAYLOAD, TestSession


async def _signup_and_get_tokens(client):
    resp = await client.post("/auth/signup", json=USER_PAYLOAD)
    assert resp.status_code == 200
    data = resp.json()
    return data["access_token"], data["refresh_token"], data["user"]


async def test_refresh_issues_new_pair(client):
    _, refresh_token, user = await _signup_and_get_tokens(client)

    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})

    assert resp.status_code == 200
    data = resp.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["id"] == user["id"]
    # New refresh token is different from the one we sent (rotation)
    assert data["refresh_token"] != refresh_token


async def test_refresh_with_invalid_token(client):
    resp = await client.post("/auth/refresh", json={"refresh_token": "garbage"})

    assert resp.status_code == 401


async def test_logout_revokes_refresh_token(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # Logout should succeed
    resp = await client.post("/auth/logout", json={"refresh_token": refresh_token})
    assert resp.status_code == 204

    # Refresh with the same token should now fail
    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 401


async def test_logout_twice_is_idempotent(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # First logout
    resp = await client.post("/auth/logout", json={"refresh_token": refresh_token})
    assert resp.status_code == 204

    # Second logout — should not error
    resp = await client.post("/auth/logout", json={"refresh_token": refresh_token})
    assert resp.status_code == 204


async def test_refresh_rotates_old_token(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # First refresh — should succeed and rotate
    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    new_refresh_token = resp.json()["refresh_token"]

    # Old token is now revoked (rotated away)
    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 401

    # Reusing the old token triggers family revocation — new token is also dead
    resp = await client.post("/auth/refresh", json={"refresh_token": new_refresh_token})
    assert resp.status_code == 401


async def test_reusing_rotated_token_revokes_entire_family(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # Rotate once — new token issued, old revoked
    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    rotated_token = resp.json()["refresh_token"]

    # Reuse the already-rotated (old) token → reuse detection
    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 401

    # The new token should also be dead — entire family revoked
    resp = await client.post("/auth/refresh", json={"refresh_token": rotated_token})
    assert resp.status_code == 401


async def test_expired_refresh_token_rejected(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # Manually expire the refresh token in the database
    token_hash = hash_refresh_token(refresh_token)
    async with TestSession() as session:
        stored = await get_refresh_token_by_hash(session, token_hash)
        assert stored is not None
        stored.expires_at = datetime.now(UTC) - timedelta(days=1)
        await session.commit()

    resp = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 401