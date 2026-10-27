async def test_body_size_normal_request(client):
    """Normal request under the size limit succeeds."""
    resp = await client.get("/health/live")
    assert resp.status_code == 200


async def test_body_size_oversized_request(client):
    """Request body exceeding the limit returns 413 Payload Too Large."""
    large_body = {"padding": "x" * 2_000_000}
    resp = await client.post("/auth/signup", json=large_body)
    assert resp.status_code == 413
    assert "too large" in resp.json()["detail"].lower()