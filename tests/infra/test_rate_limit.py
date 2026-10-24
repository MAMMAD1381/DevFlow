from app.config import settings


async def test_auth_rate_limit_under_limit(client):
    """First few login attempts should not be rate limited."""
    for _ in range(4):
        resp = await client.post(
            "/auth/login",
            json={"email": "nonexistent@example.com", "password": "wrong"},
        )
        # 401 (invalid credentials) is expected; 429 (rate limited) is not
        assert resp.status_code != 429


async def test_auth_rate_limit_exceeded(client):
    """After exceeding auth limit, requests return 429."""
    # Auth limit is 5 per minute
    for _ in range(5):
        await client.post(
            "/auth/login",
            json={"email": "nonexistent@example.com", "password": "wrong"},
        )

    resp = await client.post(
        "/auth/login",
        json={"email": "nonexistent@example.com", "password": "wrong"},
    )
    assert resp.status_code == 429


async def test_auth_rate_limit_retry_after(client):
    """429 response includes Retry-After header."""
    for _ in range(5):
        await client.post(
            "/auth/login",
            json={"email": "nonexistent@example.com", "password": "wrong"},
        )

    resp = await client.post(
        "/auth/login",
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
        resp = await client.get("/words", headers=auth_headers)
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
        resp = await client.get("/health/ready", headers={"X-Health-Token": settings.health_check_secret})
        assert resp.status_code == 200
        assert resp.status_code != 429
