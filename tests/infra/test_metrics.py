from app.config import settings


async def test_metrics_without_token_returns_404(client):
    resp = await client.get("/metrics")
    assert resp.status_code == 404


async def test_metrics_with_wrong_token_returns_404(client):
    resp = await client.get(
        "/metrics",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert resp.status_code == 404


async def test_metrics_with_correct_token_returns_200(client):
    resp = await client.get(
        "/metrics",
        headers={"Authorization": f"Bearer {settings.metrics_secret}"},
    )
    assert resp.status_code == 200
    assert "http_requests_total" in resp.text


async def test_metrics_records_http_requests(client):
    await client.get("/health/live")

    resp = await client.get(
        "/metrics",
        headers={"Authorization": f"Bearer {settings.metrics_secret}"},
    )
    assert resp.status_code == 200
    text = resp.text
    assert "http_requests_total" in text
    assert 'route="/health/live"' in text
    assert 'method="GET"' in text
    assert 'status="200"' in text


async def test_metrics_with_non_ascii_token_returns_404():
    import pytest
    from fastapi import HTTPException

    from app.deps.metrics import verify_metrics_token

    with pytest.raises(HTTPException) as exc_info:
        verify_metrics_token("Bearer caf\u00e9-token")
    assert exc_info.value.status_code == 404