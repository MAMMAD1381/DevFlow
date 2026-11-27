from tests.conftest import USER_PAYLOAD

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
        json={"email": USER_PAYLOAD["email"], "password": "newpass456"},
    )
    assert new_login.status_code == 200
    assert new_login.json()["access_token"]

    old_login = await client.post(
        "/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    assert old_login.status_code == 401


async def test_update_with_empty_body_changes_nothing(client, auth_headers):
    resp = await client.patch("/users/me", json={}, headers=auth_headers)
    assert resp.status_code == 200

    me = await client.get("/users/me", headers=auth_headers)
    data = me.json()
    assert data["username"] == USER_PAYLOAD["username"]
    assert data["phone"] == USER_PAYLOAD["phone"]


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
    resp = await client.patch("/users/me", json={"username": USER_PAYLOAD["username"]}, headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json()["username"] == USER_PAYLOAD["username"]


async def test_update_password_short_rejected(client, auth_headers):
    resp = await client.patch(
        "/users/me",
        json={"password": "short"},
        headers=auth_headers,
    )
    assert resp.status_code == 422


async def test_clear_phone_with_explicit_null(client, auth_headers):
    resp = await client.patch(
        "/users/me", json={"phone": None}, headers=auth_headers
    )
    assert resp.status_code == 200
    assert resp.json()["phone"] is None

    me = await client.get("/users/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["phone"] is None


async def test_update_blank_username_rejected(client, auth_headers):
    resp = await client.patch(
        "/users/me", json={"username": "   "}, headers=auth_headers
    )
    assert resp.status_code == 422


async def test_update_too_long_username_rejected(client, auth_headers):
    resp = await client.patch(
        "/users/me", json={"username": "a" * 51}, headers=auth_headers
    )
    assert resp.status_code == 422


async def test_update_explicit_null_username_and_password_rejected(
    client, auth_headers
):
    resp_user = await client.patch(
        "/users/me", json={"username": None}, headers=auth_headers
    )
    assert resp_user.status_code == 422

    resp_pw = await client.patch(
        "/users/me", json={"password": None}, headers=auth_headers
    )
    assert resp_pw.status_code == 422


def test_user_response_allows_non_standard_stored_phone():
    from datetime import UTC, datetime

    from app.schemas.user import UserResponse

    res = UserResponse(
        id=1,
        username="ali",
        email="ali@example.com",
        created_at=datetime.now(UTC),
        phone="+1-555-0100",
        role="user",
    )
    assert res.phone == "+1-555-0100"