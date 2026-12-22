import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.jose import JsonWebKey, jwt
from sqlalchemy import select

from app.config import settings
from app.crud import user as user_crud
from app.models.oauth_account import OAuthAccount
from app.models.user import User
from app.redis import get_redis
from app.security.password import hash_password
from app.service import oauth as oauth_service
from tests.conftest import USER_PAYLOAD, TestSession, signup_and_verify

_PRIVATE_KEY = JsonWebKey.generate_key("RSA", 2048, is_private=True)
_PUBLIC_JWK = {
    **_PRIVATE_KEY.as_dict(is_private=False),
    "kid": "google-test-kid",
    "use": "sig",
    "alg": "RS256",
}


def _sign_id_token(
    *,
    sub: str,
    email: str,
    nonce: str,
    email_verified: bool | str = True,
    aud: str = "test-google-client-id",
    iss: str = "https://accounts.google.com",
    name: str | None = "Google User",
    exp_offset: int = 3600,
    key=_PRIVATE_KEY,
) -> str:
    now = int(time.time())
    payload: dict[str, object] = {
        "iss": iss,
        "aud": aud,
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "nonce": nonce,
        "iat": now,
        "exp": now + exp_offset,
    }
    if name is not None:
        payload["name"] = name
    raw = jwt.encode({"alg": "RS256", "kid": "google-test-kid"}, payload, key)
    return raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)


def _configure_google_oauth(
    monkeypatch,
    *,
    token_factory,
    jwks_override: dict | None = None,
    captured_token_requests: list[str] | None = None,
):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "google_client_id", "test-google-client-id")
    monkeypatch.setattr(settings, "google_client_secret", "test-google-client-secret")
    monkeypatch.setattr(
        settings,
        "google_redirect_uri",
        "http://test/api/v1/auth/google/callback",
    )
    monkeypatch.setattr(settings, "frontend_url", "http://localhost:5173")

    jwks_payload = jwks_override or {"keys": [_PUBLIC_JWK]}

    def _handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == oauth_service.GOOGLE_TOKEN_URL:
            body_text = request.content.decode("utf-8")
            if captured_token_requests is not None:
                captured_token_requests.append(body_text)
            form = parse_qs(body_text)
            code = form.get("code", [""])[0]
            return httpx.Response(200, json=token_factory(code, form))
        if str(request.url) == oauth_service.GOOGLE_JWKS_URL:
            return httpx.Response(200, json=jwks_payload)
        raise AssertionError(f"Unexpected outbound URL: {request.url}")

    transport = httpx.MockTransport(_handler)
    real_async_client = httpx.AsyncClient
    real_oauth_client = AsyncOAuth2Client

    def _mock_httpx_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_async_client(*args, **kwargs)

    def _mock_oauth_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_oauth_client(*args, **kwargs)

    monkeypatch.setattr(oauth_service, "_build_http_client", _mock_httpx_client)
    monkeypatch.setattr(oauth_service, "AsyncOAuth2Client", _mock_oauth_client)


async def _start_login_and_get_state(client) -> tuple[str, str]:
    login_resp = await client.get("/api/v1/auth/google/login", follow_redirects=False)
    assert login_resp.status_code == 302
    location = login_resp.headers["location"]
    parsed = urlparse(location)
    params = parse_qs(parsed.query)
    state = params["state"][0]
    redis = get_redis()
    assert redis is not None
    raw_state = await redis.get(f"oauth:state:{state}")
    assert raw_state is not None
    nonce = json.loads(raw_state)["nonce"]
    return state, nonce


async def test_google_login_unconfigured_returns_503(client, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", None)
    monkeypatch.setattr(settings, "google_client_secret", None)

    resp = await client.get("/api/v1/auth/google/login", follow_redirects=False)
    assert resp.status_code == 503


async def test_google_login_redirects_with_pkce_state_and_nonce(client, monkeypatch):
    _configure_google_oauth(monkeypatch, token_factory=lambda _c, _f: {})

    resp = await client.get("/api/v1/auth/google/login", follow_redirects=False)
    assert resp.status_code == 302

    location = resp.headers["location"]
    parsed = urlparse(location)
    assert parsed.scheme == "https"
    assert parsed.netloc == "accounts.google.com"
    params = parse_qs(parsed.query)
    assert params["client_id"] == ["test-google-client-id"]
    assert params["code_challenge_method"] == ["S256"]
    assert "code_challenge" in params
    assert "state" in params
    assert "nonce" in params
    assert "openid" in params["scope"][0]

    redis = get_redis()
    assert redis is not None
    saved = await redis.get(f"oauth:state:{params['state'][0]}")
    assert saved is not None
    saved_data = json.loads(saved)
    assert saved_data["nonce"] == params["nonce"][0]
    assert saved_data["code_verifier"]


async def test_google_oauth_new_user_exchange_and_set_local_password(
    client, monkeypatch
):
    captured_bodies: list[str] = []
    state_holder: dict[str, str] = {}

    def _token_factory(code: str, form: dict[str, list[str]]) -> dict:
        assert code == "auth-code-new-user"
        assert "code_verifier" in form
        id_tok = _sign_id_token(
            sub="google-sub-1001",
            email="oauth.user@example.com",
            nonce=state_holder["nonce"],
            name="OAuth Learner",
        )
        return {
            "token_type": "Bearer",
            "access_token": "google-access-token-secret",
            "refresh_token": "google-refresh-token-secret",
            "expires_in": 3600,
            "id_token": id_tok,
        }

    _configure_google_oauth(
        monkeypatch,
        token_factory=_token_factory,
        captured_token_requests=captured_bodies,
    )

    state, nonce = await _start_login_and_get_state(client)
    state_holder["nonce"] = nonce

    callback_resp = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "auth-code-new-user", "state": state},
        follow_redirects=False,
    )
    assert callback_resp.status_code == 302
    assert len(captured_bodies) == 1

    # State is single-use: replaying the callback fails
    replay_callback = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "auth-code-new-user", "state": state},
        follow_redirects=False,
    )
    assert replay_callback.status_code == 400

    # Redirect URL contains short-lived code only, never JWTs or provider tokens
    redirect_loc = callback_resp.headers["location"]
    parsed_redirect = urlparse(redirect_loc)
    assert parsed_redirect.path == "/auth/callback"
    assert "access_token" not in redirect_loc
    assert "refresh_token" not in redirect_loc
    exchange_code = parse_qs(parsed_redirect.query)["code"][0]

    exchange_resp = await client.post(
        "/api/v1/auth/google/exchange",
        json={"code": exchange_code},
    )
    assert exchange_resp.status_code == 200
    tokens = exchange_resp.json()
    assert tokens["access_token"]
    assert tokens["refresh_token"]
    assert tokens["user"]["email"] == "oauth.user@example.com"
    assert tokens["user"]["email_verified"] is True
    assert tokens["user"]["has_password"] is False
    assert tokens["user"]["username"] == "oauth_learner"

    # Exchange code is single-use
    reused_exchange = await client.post(
        "/api/v1/auth/google/exchange",
        json={"code": exchange_code},
    )
    assert reused_exchange.status_code == 401

    # Password login fails while password_hash is None
    pre_pw_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "oauth.user@example.com", "password": "anything123"},
    )
    assert pre_pw_login.status_code == 401

    # Verify OAuthAccount exists and no Google tokens are stored
    async with TestSession() as session:
        oauth_row = (
            await session.execute(
                select(OAuthAccount).where(
                    OAuthAccount.provider == "google",
                    OAuthAccount.provider_subject == "google-sub-1001",
                )
            )
        ).scalar_one()
        assert oauth_row.user_id == tokens["user"]["id"]
        assert not hasattr(oauth_row, "access_token")
        assert not hasattr(oauth_row, "refresh_token")

        db_user = await session.get(User, tokens["user"]["id"])
        assert db_user is not None
        assert db_user.password_hash is None

    # Set an initial local password in Profile via PATCH /users/me
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    set_pw_resp = await client.patch(
        "/api/v1/users/me",
        json={"password": "NewLocalPassword123"},
        headers=headers,
    )
    assert set_pw_resp.status_code == 200
    assert set_pw_resp.json()["has_password"] is True

    # Old refresh token was revoked when setting password
    refresh_old = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_old.status_code == 401

    # Local password login now succeeds
    local_login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "oauth.user@example.com",
            "password": "NewLocalPassword123",
        },
    )
    assert local_login.status_code == 200
    assert local_login.json()["user"]["has_password"] is True

    # Returning Google login reuses the same User via (provider, provider_subject)
    state_ret, nonce_ret = await _start_login_and_get_state(client)
    state_holder["nonce"] = nonce_ret
    ret_cb = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "auth-code-new-user", "state": state_ret},
        follow_redirects=False,
    )
    assert ret_cb.status_code == 302
    ret_code = parse_qs(urlparse(ret_cb.headers["location"]).query)["code"][0]
    ret_ex = await client.post("/api/v1/auth/google/exchange", json={"code": ret_code})
    assert ret_ex.status_code == 200
    assert ret_ex.json()["user"]["id"] == tokens["user"]["id"]
    assert ret_ex.json()["user"]["has_password"] is True


async def test_google_oauth_username_collision_generates_unique_username(
    client, monkeypatch
):
    # Pre-create user with username "ali"
    await signup_and_verify(client, USER_PAYLOAD)
    state_holder: dict[str, str] = {}

    def _token_factory(_code: str, _form: dict) -> dict:
        return {
            "token_type": "Bearer",
            "id_token": _sign_id_token(
                sub="google-sub-ali-clone",
                email="ali.google@example.com",
                nonce=state_holder["nonce"],
                name="ali",
            ),
        }

    _configure_google_oauth(monkeypatch, token_factory=_token_factory)
    state, nonce = await _start_login_and_get_state(client)
    state_holder["nonce"] = nonce

    cb = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "c1", "state": state},
        follow_redirects=False,
    )
    assert cb.status_code == 302
    code = parse_qs(urlparse(cb.headers["location"]).query)["code"][0]

    ex = await client.post("/api/v1/auth/google/exchange", json={"code": code})
    assert ex.status_code == 200
    username = ex.json()["user"]["username"]
    assert username.startswith("ali_")
    assert username != "ali"


async def test_google_oauth_safely_links_verified_local_user_and_rejects_unverified_collision(
    client, monkeypatch
):
    # 1. Existing verified local user gets auto-linked by email
    verified_signup = await signup_and_verify(client, USER_PAYLOAD)
    assert verified_signup.status_code == 200
    local_user_id = verified_signup.json()["user"]["id"]

    state_holder: dict[str, str] = {}
    subject_holder: dict[str, str] = {
        "sub": "google-sub-linked-ali",
        "email": USER_PAYLOAD["email"],
    }

    def _token_factory(_code: str, _form: dict) -> dict:
        return {
            "token_type": "Bearer",
            "id_token": _sign_id_token(
                sub=subject_holder["sub"],
                email=subject_holder["email"],
                nonce=state_holder["nonce"],
                name="Ali Verified",
            ),
        }

    _configure_google_oauth(monkeypatch, token_factory=_token_factory)

    state, nonce = await _start_login_and_get_state(client)
    state_holder["nonce"] = nonce

    cb = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "link-code", "state": state},
        follow_redirects=False,
    )
    assert cb.status_code == 302
    ex_code = parse_qs(urlparse(cb.headers["location"]).query)["code"][0]
    ex_resp = await client.post("/api/v1/auth/google/exchange", json={"code": ex_code})
    assert ex_resp.status_code == 200
    assert ex_resp.json()["user"]["id"] == local_user_id
    assert ex_resp.json()["user"]["has_password"] is True

    # 2. Existing UNVERIFIED local user must NOT be auto-linked (409 collision)
    async with TestSession() as session:
        await user_crud.create_user(
            session,
            username="unverified_victim",
            role="user",
            email="victim@example.com",
            phone=None,
            password_hash=hash_password("victimpass123"),
            email_verified=False,
        )

    subject_holder["sub"] = "google-sub-victim"
    subject_holder["email"] = "victim@example.com"
    state2, nonce2 = await _start_login_and_get_state(client)
    state_holder["nonce"] = nonce2

    unsafe_cb = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "unsafe-code", "state": state2},
        follow_redirects=False,
    )
    assert unsafe_cb.status_code == 409


async def test_google_callback_rejects_unverified_claim_and_invalid_tokens(
    client, monkeypatch
):
    state_holder: dict[str, str] = {}
    other_key = JsonWebKey.generate_key("RSA", 2048, is_private=True)
    token_mode: dict[str, str] = {"mode": "unverified"}

    def _token_factory(_code: str, _form: dict) -> dict:
        mode = token_mode["mode"]
        if mode == "unverified":
            tok = _sign_id_token(
                sub="sub-unv",
                email="unverified@example.com",
                nonce=state_holder["nonce"],
                email_verified=False,
            )
        elif mode == "wrong_nonce":
            tok = _sign_id_token(
                sub="sub-nonce",
                email="nonce@example.com",
                nonce="different-nonce",
            )
        elif mode == "wrong_aud":
            tok = _sign_id_token(
                sub="sub-aud",
                email="aud@example.com",
                nonce=state_holder["nonce"],
                aud="someone-elses-client-id",
            )
        elif mode == "expired":
            tok = _sign_id_token(
                sub="sub-exp",
                email="exp@example.com",
                nonce=state_holder["nonce"],
                exp_offset=-60,
            )
        else:
            tok = _sign_id_token(
                sub="sub-sig",
                email="sig@example.com",
                nonce=state_holder["nonce"],
                key=other_key,
            )
        return {"token_type": "Bearer", "id_token": tok}

    _configure_google_oauth(monkeypatch, token_factory=_token_factory)

    # Error param from Google consent screen
    err_cb = await client.get(
        "/api/v1/auth/google/callback",
        params={"error": "access_denied"},
        follow_redirects=False,
    )
    assert err_cb.status_code == 401

    # Missing code/state
    missing_cb = await client.get(
        "/api/v1/auth/google/callback",
        follow_redirects=False,
    )
    assert missing_cb.status_code == 400

    # Unverified email claim -> 403
    state1, nonce1 = await _start_login_and_get_state(client)
    state_holder["nonce"] = nonce1
    unv_cb = await client.get(
        "/api/v1/auth/google/callback",
        params={"code": "c", "state": state1},
        follow_redirects=False,
    )
    assert unv_cb.status_code == 403

    # Wrong nonce, wrong aud, expired, bad signature -> all 401
    for mode in ("wrong_nonce", "wrong_aud", "expired", "bad_sig"):
        token_mode["mode"] = mode
        st, nc = await _start_login_and_get_state(client)
        state_holder["nonce"] = nc
        resp = await client.get(
            "/api/v1/auth/google/callback",
            params={"code": "c", "state": st},
            follow_redirects=False,
        )
        assert resp.status_code == 401, f"expected 401 for mode={mode}"


async def test_google_exchange_rejects_expired_or_unknown_code(client, monkeypatch):
    _configure_google_oauth(monkeypatch, token_factory=lambda _c, _f: {})

    resp = await client.post(
        "/api/v1/auth/google/exchange",
        json={"code": "nonexistent-or-expired-code"},
    )
    assert resp.status_code == 401
