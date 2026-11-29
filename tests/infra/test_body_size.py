import json


async def test_body_size_normal_request(client):
    """Normal request under the size limit succeeds."""
    resp = await client.get("/health/live")
    assert resp.status_code == 200


async def test_body_size_oversized_request(client):
    """Request body exceeding the limit returns 413 Payload Too Large."""
    large_body = {"padding": "x" * 2_000_000}
    resp = await client.post("/api/v1/auth/signup", json=large_body)
    assert resp.status_code == 413
    assert "too large" in resp.json()["detail"].lower()


async def test_body_size_oversized_chunked_request_returns_413(client):
    """Chunked request without Content-Length exceeding max size still returns 413."""

    async def _oversized_chunks():
        for _ in range(20):
            yield b"x" * 100_000

    resp = await client.post(
        "/api/v1/auth/signup",
        content=_oversized_chunks(),
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 413
    assert "too large" in resp.json()["detail"].lower()


async def test_body_size_small_chunked_request_succeeds(client):
    """Chunked request under max size replays body normally."""
    payload = json.dumps(
        {
            "username": "chunkeduser",
            "email": "chunked@example.com",
            "password": "secret123",
        }
    ).encode()
    midpoint = len(payload) // 2

    async def _small_chunks():
        yield payload[:midpoint]
        yield payload[midpoint:]

    resp = await client.post(
        "/api/v1/auth/signup",
        content=_small_chunks(),
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()
