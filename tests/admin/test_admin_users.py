from app.config import settings
from tests.conftest import USER_PAYLOAD

ADMIN_PAYLOAD = {
    **USER_PAYLOAD,
    "username": "adminuser",
    "email": settings.admin_email,
    "phone": "09120001111",
}


async def test_signup_with_admin_email_gets_admin_role(client):
    resp = await client.post("/auth/signup", json=ADMIN_PAYLOAD)

    assert resp.status_code == 200
    assert resp.json()["user"]["role"] == "admin"


async def test_signup_with_non_admin_email_gets_user_role(client):
    resp = await client.post("/auth/signup", json=USER_PAYLOAD)

    assert resp.status_code == 200
    assert resp.json()["user"]["role"] == "user"


async def test_admin_users_without_token_returns_401(client):
    resp = await client.get("/admin/users")
    assert resp.status_code == 401


async def test_admin_users_with_garbage_token_returns_401(client):
    resp = await client.get(
        "/admin/users", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert resp.status_code == 401


async def test_admin_users_as_regular_user_returns_403(client):
    await client.post("/auth/signup", json=USER_PAYLOAD)
    login_resp = await client.post(
        "/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    resp = await client.get("/admin/users", headers=headers)
    assert resp.status_code == 403
    assert resp.json()["detail"] == "not authorized"


async def test_admin_users_as_admin_returns_200(client):
    await client.post("/auth/signup", json=ADMIN_PAYLOAD)
    login_resp = await client.post(
        "/auth/login",
        json={"email": ADMIN_PAYLOAD["email"], "password": ADMIN_PAYLOAD["password"]},
    )
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    resp = await client.get("/admin/users", headers=headers)
    assert resp.status_code == 200
    users = resp.json()
    assert isinstance(users, list)
    assert any(u["email"] == ADMIN_PAYLOAD["email"] for u in users)


async def test_admin_users_lists_all_users(client):
    await client.post("/auth/signup", json=ADMIN_PAYLOAD)
    await client.post("/auth/signup", json=USER_PAYLOAD)

    login_resp = await client.post(
        "/auth/login",
        json={"email": ADMIN_PAYLOAD["email"], "password": ADMIN_PAYLOAD["password"]},
    )
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    resp = await client.get("/admin/users", headers=headers)
    assert resp.status_code == 200
    users = resp.json()
    assert len(users) == 2
    emails = {u["email"] for u in users}
    assert ADMIN_PAYLOAD["email"] in emails
    assert USER_PAYLOAD["email"] in emails


async def test_admin_users_pagination(client):
    await client.post("/auth/signup", json=ADMIN_PAYLOAD)
    await client.post("/auth/signup", json=USER_PAYLOAD)
    third_payload = {
        "username": "thirduser",
        "email": "third@example.com",
        "password": "thirdpass123",
        "phone": "09120003333",
    }
    await client.post("/auth/signup", json=third_payload)

    login_resp = await client.post(
        "/auth/login",
        json={"email": ADMIN_PAYLOAD["email"], "password": ADMIN_PAYLOAD["password"]},
    )
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

    resp = await client.get("/admin/users?limit=2", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 2

    resp = await client.get("/admin/users?offset=2&limit=2", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1