import pytest

from app.config import settings
from tests.conftest import signup_and_verify


@pytest.mark.asyncio
async def test_e2e_full_user_flow(client):
    """Complete user journey: signup -> login -> add word -> list -> review -> profile -> delete."""

    # 1. Signup
    resp = await signup_and_verify(
        client,
        {
            "username": "e2euser",
            "email": "e2e@example.com",
            "password": "secret123",
            "phone": "09120000000",
        },
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()

    # 2. Login
    resp = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "e2e@example.com",
            "password": "secret123",
        },
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Add a word
    resp = await client.post(
        "/api/v1/words",
        json={
            "word": "hello",
            "meaning": "a greeting",
            "example_sentence": "Hello, world!",
        },
        headers=headers,
    )
    assert resp.status_code == 201
    word_id = resp.json()["id"]

    # 4. List words
    resp = await client.get("/api/v1/words", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    results = data["items"]
    assert any(w["id"] == word_id for w in results)

    # 5. Get the word
    resp = await client.get(f"/api/v1/words/{word_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["word"] == "hello"

    # 6. Update the word
    resp = await client.patch(
        f"/api/v1/words/{word_id}",
        json={
            "word": "hello",
            "meaning": "a friendly greeting",
            "example_sentence": "Hello, everyone!",
        },
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["meaning"] == "a friendly greeting"

    # 7. Review the word
    resp = await client.post(
        f"/api/v1/words/{word_id}/review", json={"rating": "good"}, headers=headers
    )
    assert resp.status_code == 200
    assert resp.json()["word_id"] == word_id

    # 8. Get due words (may be empty if next_review is in the future)
    resp = await client.get("/api/v1/words/due", headers=headers)
    assert resp.status_code == 200

    # 9. Get review history
    resp = await client.get(f"/api/v1/words/{word_id}/reviews", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()["items"]) >= 1

    # 10. Get profile
    resp = await client.get("/api/v1/users/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["username"] == "e2euser"

    # 11. Update profile
    resp = await client.patch(
        "/api/v1/users/me",
        json={
            "username": "e2euser_updated",
            "phone": "09129999999",
        },
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["username"] == "e2euser_updated"

    # 12. Delete account
    resp = await client.delete("/api/v1/users/me", headers=headers)
    assert resp.status_code == 204

    # 13. Verify token no longer works
    resp = await client.get("/api/v1/users/me", headers=headers)
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_e2e_cross_user_isolation(client, monkeypatch):
    """User A cannot access User B's words."""
    monkeypatch.setattr(settings, "rate_limit_enabled", False)

    # User A signs up and adds a word
    await signup_and_verify(
        client,
        {
            "username": "usera",
            "email": "usera@example.com",
            "password": "secret123",
            "phone": "09121111111",
        },
    )
    resp = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "usera@example.com",
            "password": "secret123",
        },
    )
    token_a = resp.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    resp = await client.post(
        "/api/v1/words",
        json={
            "word": "secret",
            "meaning": "only for user A",
            "example_sentence": "this is secret",
        },
        headers=headers_a,
    )
    assert resp.status_code == 201
    word_id_a = resp.json()["id"]

    # User B signs up
    await signup_and_verify(
        client,
        {
            "username": "userb",
            "email": "userb@example.com",
            "password": "secret123",
            "phone": "09122222222",
        },
    )
    resp = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "userb@example.com",
            "password": "secret123",
        },
    )
    token_b = resp.json()["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User B tries to access User A's word -> 404 (not found / not owned)
    resp = await client.get(f"/api/v1/words/{word_id_a}", headers=headers_b)
    assert resp.status_code == 404

    # User B tries to update User A's word -> 404
    resp = await client.patch(
        f"/api/v1/words/{word_id_a}",
        json={
            "word": "hacked",
            "meaning": "nope",
            "example_sentence": "nope",
        },
        headers=headers_b,
    )
    assert resp.status_code == 404

    # User B tries to delete User A's word -> 404
    resp = await client.delete(f"/api/v1/words/{word_id_a}", headers=headers_b)
    assert resp.status_code == 404

    # User B's word list should not contain User A's word
    resp = await client.get("/api/v1/words", headers=headers_b)
    assert resp.status_code == 200
    data = resp.json()
    results = data["items"]
    assert not any(w["id"] == word_id_a for w in results)
