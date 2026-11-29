from app.config import settings

ALLOWED_ORIGIN = settings.cors_origins.split(",")[0].strip()


async def test_cors_preflight_returns_200(client):
    """Preflight OPTIONS request should be allowed with CORS headers."""
    resp = await client.options(
        "/api/v1/words",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


async def test_cors_actual_request_includes_origin_header(client):
    """Actual request with Origin gets Access-Control-Allow-Origin header."""
    resp = await client.get(
        "/health/live",
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


async def test_cors_without_origin_header(client):
    """Request without Origin still works normally."""
    resp = await client.get("/health/live")
    assert resp.status_code == 200
