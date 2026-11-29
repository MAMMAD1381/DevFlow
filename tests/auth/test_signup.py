from app.crud.user import get_user_by_email
from tests.conftest import USER_PAYLOAD, TestSession


async def test_valid_signup(client):
    resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)

    assert resp.status_code == 200
    data = resp.json()["user"]
    assert data["username"] == "ali"
    assert data["email"] == "ali@example.com"
    assert data["phone"] == "09123456789"
    assert data["role"] == "user"
    assert "password_hash" not in data
    assert "id" in data


async def test_signup_without_phone(client):
    payload = {**USER_PAYLOAD, "phone": None}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 200
    assert resp.json()["user"]["phone"] is None


async def test_signup_omitting_phone_field(client):
    payload = {k: v for k, v in USER_PAYLOAD.items() if k != "phone"}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 200
    assert resp.json()["user"]["phone"] is None


async def test_signup_with_bad_phone(client):
    payload = {**USER_PAYLOAD, "phone": "123"}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_duplicate_email(client):
    await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    second = {**USER_PAYLOAD, "username": "reza"}

    resp = await client.post("/api/v1/auth/signup", json=second)

    assert resp.status_code == 409


async def test_duplicate_username(client):
    await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    second = {**USER_PAYLOAD, "email": "reza@example.com"}

    resp = await client.post("/api/v1/auth/signup", json=second)

    assert resp.status_code == 409


async def test_duplicate_phone(client):
    await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    second = {**USER_PAYLOAD, "email": "reza@example.com", "username": "reza"}

    resp = await client.post("/api/v1/auth/signup", json=second)

    assert resp.status_code == 409


async def test_role_cannot_be_injected(client):
    payload = {**USER_PAYLOAD, "role": "admin"}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 200
    assert resp.json()["user"]["role"] == "user"


async def test_invalid_email(client):
    payload = {**USER_PAYLOAD, "email": "not-an-email"}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_missing_username(client):
    payload = {k: v for k, v in USER_PAYLOAD.items() if k != "username"}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_password_is_hashed_in_db(client):
    await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)

    async with TestSession() as session:
        user = await get_user_by_email(session, email=USER_PAYLOAD["email"])

    assert user is not None
    assert user.password_hash != "secret123"
    assert "secret123" not in user.password_hash


async def test_signup_short_password_rejected(client):
    payload = {**USER_PAYLOAD, "password": "short"}
    resp = await client.post("/api/v1/auth/signup", json=payload)
    assert resp.status_code == 422


async def test_signup_race_condition_duplicate_returns_409(client, monkeypatch):
    from app.crud import user as user_crud

    first = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    assert first.status_code == 200

    async def _bypass_precheck(db, email: str):
        return None

    monkeypatch.setattr(user_crud, "get_user_by_email", _bypass_precheck)

    raced = await client.post(
        "/api/v1/auth/signup",
        json={**USER_PAYLOAD, "username": "reza", "phone": "09129998877"},
    )
    assert raced.status_code == 409


async def test_signup_blank_username_rejected(client):
    resp = await client.post(
        "/api/v1/auth/signup", json={**USER_PAYLOAD, "username": "   "}
    )
    assert resp.status_code == 422


async def test_signup_too_long_username_rejected(client):
    resp = await client.post(
        "/api/v1/auth/signup", json={**USER_PAYLOAD, "username": "a" * 51}
    )
    assert resp.status_code == 422


async def test_signup_too_long_email_rejected(client):
    long_email = f"{'a' * 245}@example.com"  # 257 chars > 255
    resp = await client.post(
        "/api/v1/auth/signup", json={**USER_PAYLOAD, "email": long_email}
    )
    assert resp.status_code == 422
