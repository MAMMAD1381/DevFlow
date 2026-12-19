import asyncio
from datetime import UTC, datetime, timedelta

from app.crud.refresh_token import (
    get_refresh_token_by_hash,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.security.jwt import hash_refresh_token
from tests.conftest import USER_PAYLOAD, TestSession, signup_and_verify


async def _signup_and_get_tokens(client):
    resp = await signup_and_verify(client, USER_PAYLOAD)
    assert resp.status_code == 200
    data = resp.json()
    return data["access_token"], data["refresh_token"], data["user"]


async def test_refresh_issues_new_pair(client):
    _, refresh_token, user = await _signup_and_get_tokens(client)

    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["id"] == user["id"]
    # New refresh token is different from the one we sent (rotation)
    assert data["refresh_token"] != refresh_token


async def test_refresh_with_invalid_token(client):
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": "garbage"})

    assert resp.status_code == 401


async def test_logout_revokes_refresh_token(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # Logout should succeed
    resp = await client.post(
        "/api/v1/auth/logout", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 204

    # Refresh with the same token should now fail
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 401


async def test_logout_twice_is_idempotent(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # First logout
    resp = await client.post(
        "/api/v1/auth/logout", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 204

    # Second logout ? should not error
    resp = await client.post(
        "/api/v1/auth/logout", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 204


async def test_refresh_rotates_old_token(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # First refresh ? should succeed and rotate
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 200
    new_refresh_token = resp.json()["refresh_token"]

    # Old token is now revoked (rotated away)
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 401

    # Reusing the old token triggers family revocation ? new token is also dead
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_refresh_token}
    )
    assert resp.status_code == 401


async def test_reusing_rotated_token_revokes_entire_family(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    # Rotate once ? new token issued, old revoked
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 200
    rotated_token = resp.json()["refresh_token"]

    # Reuse the already-rotated (old) token ? reuse detection
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 401

    # The new token should also be dead ? entire family revoked
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": rotated_token}
    )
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

    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert resp.status_code == 401


async def test_concurrent_refresh_allows_only_one_winner_and_revokes_family(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)

    resp1, resp2 = await asyncio.gather(
        client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token}),
        client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token}),
    )

    assert sorted([resp1.status_code, resp2.status_code]) == [200, 401]

    winner = resp1 if resp1.status_code == 200 else resp2
    new_refresh_token = winner.json()["refresh_token"]

    # The concurrent loser triggered reuse detection, revoking the entire family
    resp_after = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_refresh_token}
    )
    assert resp_after.status_code == 401


async def test_rotate_refresh_token_returns_none_if_already_revoked(client):
    _, refresh_token, _ = await _signup_and_get_tokens(client)
    token_hash = hash_refresh_token(refresh_token)
    new_hash = hash_refresh_token("brand-new-token")

    async with TestSession() as session_a, TestSession() as session_b:
        stored = await get_refresh_token_by_hash(session_a, token_hash)
        assert stored is not None

        # Another session revokes the token before rotation commits
        await revoke_refresh_token(session_b, stored.id)

        rotated = await rotate_refresh_token(
            session_a,
            old_token=stored,
            new_token_hash=new_hash,
            family_id=stored.family_id,
        )
        assert rotated is None

        # Rolled-back candidate token must not exist in DB
        assert await get_refresh_token_by_hash(session_b, new_hash) is None
