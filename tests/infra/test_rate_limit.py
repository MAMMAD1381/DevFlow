from redis.exceptions import RedisError

import app.middleware.rate_limit as rate_limit_module
import app.redis as redis_module
from app.config import settings


async def test_auth_rate_limit_under_limit(client):
    """First few login attempts should not be rate limited."""
    for _ in range(4):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@example.com", "password": "wrong"},
        )
        # 401 (invalid credentials) is expected; 429 (rate limited) is not
        assert resp.status_code != 429


async def test_auth_rate_limit_exceeded(client):
    """After exceeding auth limit, requests return 429."""
    # Auth limit is 5 per minute
    for _ in range(5):
        await client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@example.com", "password": "wrong"},
        )

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@example.com", "password": "wrong"},
    )
    assert resp.status_code == 429


async def test_auth_rate_limit_retry_after(client):
    """429 response includes Retry-After header."""
    for _ in range(5):
        await client.post(
            "/api/v1/auth/login",
            json={"email": "nonexistent@example.com", "password": "wrong"},
        )

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@example.com", "password": "wrong"},
    )
    assert resp.status_code == 429
    retry_after = resp.headers.get("retry-after")
    assert retry_after is not None
    assert retry_after.isdigit()
    assert int(retry_after) > 0


async def test_api_rate_limit_higher_than_auth(client, auth_headers):
    """General API endpoints have a higher rate limit than auth."""
    # Auth limit is 5/min; API limit is 60/min. 10 requests should be fine.
    for _ in range(10):
        resp = await client.get("/api/v1/words", headers=auth_headers)
        assert resp.status_code != 429


async def test_health_live_not_rate_limited(client):
    """Health endpoints are exempt from rate limiting."""
    for _ in range(20):
        resp = await client.get("/health/live")
        assert resp.status_code == 200
        assert resp.status_code != 429


async def test_health_ready_not_rate_limited(client):
    """Health ready endpoint is exempt from rate limiting."""
    for _ in range(20):
        resp = await client.get(
            "/health/ready", headers={"X-Health-Token": settings.health_check_secret}
        )
        assert resp.status_code == 200
        assert resp.status_code != 429


async def test_rate_limit_runtime_redis_error_fail_open_allows_request(
    client, monkeypatch
):
    async def _broken_zrem(*args, **kwargs):
        raise RedisError("redis connection dropped")

    monkeypatch.setattr(settings, "rate_limit_fail_open", True)
    monkeypatch.setattr(
        redis_module._redis_state["client"], "zremrangebyscore", _broken_zrem
    )

    resp = await client.get("/api/v1/words/due")
    assert resp.status_code == 401


async def test_rate_limit_runtime_redis_error_fail_closed_returns_503(
    client, monkeypatch
):
    async def _broken_zrem(*args, **kwargs):
        raise RedisError("redis connection dropped")

    monkeypatch.setattr(settings, "rate_limit_fail_open", False)
    monkeypatch.setattr(
        redis_module._redis_state["client"], "zremrangebyscore", _broken_zrem
    )

    resp = await client.get("/api/v1/words/due")
    assert resp.status_code == 503
    assert resp.json()["detail"] == "rate limiter unavailable"


async def test_rate_limit_missing_redis_respects_fail_closed(client, monkeypatch):
    async def _no_redis():
        return None

    monkeypatch.setattr(settings, "rate_limit_fail_open", False)
    monkeypatch.setattr(rate_limit_module, "ensure_redis", _no_redis)

    resp = await client.get("/api/v1/words/due")
    assert resp.status_code == 503


async def test_rate_limit_same_timestamp_uses_unique_members_and_eval(
    client, monkeypatch
):
    calls = []

    class _EvalRedis:
        async def eval(self, script, numkeys, key, now, window, limit, member):
            calls.append((key, now, window, limit, member))
            if len(calls) > 2:
                return [0, 30]
            return [1, 0]

    fake_eval_redis = _EvalRedis()

    async def _get_eval_redis():
        return fake_eval_redis

    def _fixed_time():
        return 1700000000.0

    monkeypatch.setattr(settings, "rate_limit_auth_requests", 2)
    monkeypatch.setattr(rate_limit_module, "ensure_redis", _get_eval_redis)
    monkeypatch.setattr(rate_limit_module.time, "time", _fixed_time)

    r1 = await client.post(
        "/api/v1/auth/login", json={"email": "x@y.com", "password": "pw"}
    )
    r2 = await client.post(
        "/api/v1/auth/login", json={"email": "x@y.com", "password": "pw"}
    )
    r3 = await client.post(
        "/api/v1/auth/login", json={"email": "x@y.com", "password": "pw"}
    )

    assert r1.status_code != 429
    assert r2.status_code != 429
    assert r3.status_code == 429
    assert calls[0][4] != calls[1][4]


async def test_ensure_redis_reconnects_after_cooldown(monkeypatch):
    fake_client = object()
    attempts = 0

    async def _fake_init():
        nonlocal attempts
        attempts += 1
        redis_module._redis_state["client"] = fake_client

    monkeypatch.setattr(redis_module, "_redis_state", {"client": None})
    monkeypatch.setattr(
        redis_module,
        "_reconnect_state",
        {"last_attempt": -redis_module._RECONNECT_COOLDOWN_SECONDS},
    )
    monkeypatch.setattr(redis_module, "init_redis", _fake_init)

    client = await redis_module.ensure_redis()
    assert client is fake_client
    assert attempts == 1
