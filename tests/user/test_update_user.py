from tests.conftest import VALID_PAYLOAD

SECOND_USER_PAYLOAD = {
    "username": "reza",
    "email": "reza@example.com",
    "password": "secret456",
    "phone": "09129998877",
}


async def test_update_username(client, auth_headers):
    resp = await client.patch(
        "/users/me", json={"username": "newname"}, headers=auth_headers
    )

    assert resp.status_code == 200
    assert resp.json()["username"] == "newname"


async def test_update_phone(client, auth_headers):
    resp = await client.patch(
        "/users/me", json={"phone": "09121112233"}, headers=auth_headers
    )

    assert resp.status_code == 200
    assert resp.json()["phone"] == "09121112233"


async def test_update_password_then_login_with_new_one(client, auth_headers):
    resp = await client.patch(
        "/users/me", json={"password": "newpass456"}, headers=auth_headers
    )
    assert resp.status_code == 200

    new_login = await client.post(
        "/auth/login",
        json={"email": VALID_PAYLOAD["email"], "password": "newpass456"},
    )
    assert new_login.status_code == 200
    assert new_login.json()["access_token"]

    old_login = await client.post(
        "/auth/login",
        json={"email": VALID_PAYLOAD["email"], "password": VALID_PAYLOAD["password"]},
    )
    assert old_login.status_code == 401


async def test_update_with_empty_body_changes_nothing(client, auth_headers):
    resp = await client.patch("/users/me", json={}, headers=auth_headers)
    assert resp.status_code == 200

    me = await client.get("/users/me", headers=auth_headers)
    data = me.json()
    assert data["username"] == VALID_PAYLOAD["username"]
    assert data["phone"] == VALID_PAYLOAD["phone"]


async def test_update_without_token(client):
    resp = await client.patch("/users/me", json={"username": "hacker"})

    assert resp.status_code == 401


async def test_update_with_bad_phone(client, auth_headers):
    resp = await client.patch("/users/me", json={"phone": "12345"}, headers=auth_headers)

    assert resp.status_code == 422


async def test_update_to_duplicate_username(client, auth_headers):
    await client.post("/auth/signup", json=SECOND_USER_PAYLOAD)

    resp = await client.patch("/users/me", json={"username": SECOND_USER_PAYLOAD["username"]}, headers=auth_headers)

    assert resp.status_code == 409


async def test_update_to_duplicate_phone(client, auth_headers):
    await client.post("/auth/signup", json=SECOND_USER_PAYLOAD)

    resp = await client.patch("/users/me", json={"phone": SECOND_USER_PAYLOAD["phone"]}, headers=auth_headers)

    assert resp.status_code == 409


async def test_update_own_username_again_is_not_a_conflict(client, auth_headers):
    resp = await client.patch("/users/me", json={"username": VALID_PAYLOAD["username"]}, headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json()["username"] == VALID_PAYLOAD["username"]


async def test_update_password_short_rejected(client, auth_headers):
    resp = await client.patch(
        "/users/me",
        json={"password": "short"},
        headers=auth_headers,
    )
    assert resp.status_code == 422
