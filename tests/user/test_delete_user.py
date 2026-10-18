from tests.conftest import VALID_PAYLOAD


async def test_delete_account(client, auth_headers):
    resp = await client.delete("/users/me", headers=auth_headers)

    assert resp.status_code == 204


async def test_me_after_delete_returns_401(client, auth_headers):
    await client.delete("/users/me", headers=auth_headers)

    resp = await client.get("/users/me", headers=auth_headers)

    assert resp.status_code == 401


async def test_login_after_delete_returns_401(client, auth_headers):
    await client.delete("/users/me", headers=auth_headers)

    resp = await client.post(
        "/auth/login",
        json={"email": VALID_PAYLOAD["email"], "password": VALID_PAYLOAD["password"]},
    )

    assert resp.status_code == 401


async def test_delete_without_token(client):
    resp = await client.delete("/users/me")

    assert resp.status_code == 401


async def test_delete_twice_returns_401(client, auth_headers):
    first = await client.delete("/users/me", headers=auth_headers)
    second = await client.delete("/users/me", headers=auth_headers)

    assert first.status_code == 204
    assert second.status_code == 401


async def test_signup_again_after_delete(client, auth_headers):
    await client.delete("/users/me", headers=auth_headers)

    resp = await client.post("/auth/signup", json=VALID_PAYLOAD)

    assert resp.status_code == 200
