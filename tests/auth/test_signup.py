from app.crud.user import get_user_by_email
from tests.conftest import VALID_PAYLOAD, TestSession


async def test_valid_signup(client):
    resp = await client.post("/auth/signup", json=VALID_PAYLOAD)

    assert resp.status_code == 200
    data = resp.json()["user"]
    assert data["username"] == "ali"
    assert data["email"] == "ali@example.com"
    assert data["phone"] == "09123456789"
    assert data["role"] == "user"
    assert "password_hash" not in data
    assert "id" in data


async def test_signup_without_phone(client):
    payload = {**VALID_PAYLOAD, "phone": None}

    resp = await client.post("/auth/signup", json=payload)

    assert resp.status_code == 200
    assert resp.json()['user']["phone"] is None


async def test_signup_omitting_phone_field(client):
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "phone"}

    resp = await client.post("/auth/signup", json=payload)

    assert resp.status_code == 200
    assert resp.json()["user"]["phone"] is None


async def test_signup_with_bad_phone(client):
    payload = {**VALID_PAYLOAD, "phone": "123"}

    resp = await client.post("/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_duplicate_email(client):
    await client.post("/auth/signup", json=VALID_PAYLOAD)
    second = {**VALID_PAYLOAD, "username": "reza"}

    resp = await client.post("/auth/signup", json=second)

    assert resp.status_code == 409


async def test_duplicate_username(client):
    await client.post("/auth/signup", json=VALID_PAYLOAD)
    second = {**VALID_PAYLOAD, "email": "reza@example.com"}

    resp = await client.post("/auth/signup", json=second)

    assert resp.status_code == 409


async def test_duplicate_phone(client):
    await client.post("/auth/signup", json=VALID_PAYLOAD)
    second = {**VALID_PAYLOAD, "email": "reza@example.com", "username": "reza"}

    resp = await client.post("/auth/signup", json=second)

    assert resp.status_code == 409


async def test_role_cannot_be_injected(client):
    payload = {**VALID_PAYLOAD, "role": "admin"}

    resp = await client.post("/auth/signup", json=payload)

    assert resp.status_code == 200
    assert resp.json()["user"]["role"] == "user"


async def test_invalid_email(client):
    payload = {**VALID_PAYLOAD, "email": "not-an-email"}

    resp = await client.post("/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_missing_username(client):
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != "username"}

    resp = await client.post("/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_password_is_hashed_in_db(client):
    await client.post("/auth/signup", json=VALID_PAYLOAD)

    async with TestSession() as session:

        user = await get_user_by_email(session, email=VALID_PAYLOAD["email"])

    assert user is not None
    assert user.password_hash != "secret123"
    assert "secret123" not in user.password_hash


async def test_signup_short_password_rejected(client):
    payload = {**VALID_PAYLOAD, "password": "short"}
    resp = await client.post("/auth/signup", json=payload)
    assert resp.status_code == 422
