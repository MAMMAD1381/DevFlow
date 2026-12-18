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


async def test_metrics_collapses_unmatched_404_routes(client):
    await client.get("/definitely-not-a-real-route-xyz-12345")

    resp = await client.get(
        "/metrics",
        headers={"Authorization": f"Bearer {settings.metrics_secret}"},
    )
    assert resp.status_code == 200
    text = resp.text
    assert "/definitely-not-a-real-route-xyz-12345" not in text
    assert 'route="__unmatched__"' in text
    assert 'status="404"' in text


async def test_metrics_records_5xx_on_route_exception(client):
    from httpx import ASGITransport, AsyncClient

    from app.main import create_app
    from app.metrics import HTTP_REQUESTS_TOTAL

    test_app = create_app()

    @test_app.get("/_test_boom_500")
    async def _boom():
        raise RuntimeError("boom")

    before = HTTP_REQUESTS_TOTAL.labels(
        route="/_test_boom_500", method="GET", status="500"
    )._value.get()

    async with AsyncClient(
        transport=ASGITransport(app=test_app, raise_app_exceptions=False),
        base_url="http://test",
    ) as local_client:
        resp = await local_client.get("/_test_boom_500")
        assert resp.status_code == 500

    after = HTTP_REQUESTS_TOTAL.labels(
        route="/_test_boom_500", method="GET", status="500"
    )._value.get()
    assert after == before + 1

    metrics_resp = await client.get(
        "/metrics",
        headers={"Authorization": f"Bearer {settings.metrics_secret}"},
    )
    assert metrics_resp.status_code == 200
    assert 'route="/_test_boom_500"' in metrics_resp.text
    assert 'status="500"' in metrics_resp.text


async def test_metrics_middleware_records_5xx_when_downstream_raises():
    import pytest

    from app.metrics import HTTP_REQUESTS_TOTAL
    from app.middleware.metrics import MetricsMiddleware

    async def failing_app(scope, receive, send):
        raise RuntimeError("unhandled middleware crash")

    wrapped = MetricsMiddleware(failing_app)
    before = HTTP_REQUESTS_TOTAL.labels(
        route="__unmatched__", method="GET", status="500"
    )._value.get()

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        return None

    scope = {"type": "http", "method": "GET", "path": "/unhandled"}
    with pytest.raises(RuntimeError, match="unhandled middleware crash"):
        await wrapped(scope, receive, send)

    after = HTTP_REQUESTS_TOTAL.labels(
        route="__unmatched__", method="GET", status="500"
    )._value.get()
    assert after == before + 1


async def test_metrics_syncs_dynamic_db_pool_gauges(client, monkeypatch):
    from sqlalchemy.pool import QueuePool

    import app.database as database_module
    from app.metrics import DB_POOL_CHECKEDOUT, DB_POOL_MAX_OVERFLOW, DB_POOL_SIZE

    class _DummyConn:
        def rollback(self):
            return None

        def close(self):
            return None

    fake_pool = QueuePool(_DummyConn, pool_size=4, max_overflow=2)
    real_sync = database_module.sync_pool_metrics

    monkeypatch.setattr(
        "app.routes.metrics.sync_pool_metrics",
        lambda: real_sync(fake_pool),
    )

    conn = fake_pool.connect()
    try:
        resp_active = await client.get(
            "/metrics",
            headers={"Authorization": f"Bearer {settings.metrics_secret}"},
        )
        assert resp_active.status_code == 200
        assert "db_pool_size 4.0" in resp_active.text
        assert "db_pool_max_overflow 2.0" in resp_active.text
        assert "db_pool_checkedout 1.0" in resp_active.text
        assert DB_POOL_SIZE._value.get() == 4.0
        assert DB_POOL_MAX_OVERFLOW._value.get() == 2.0
        assert DB_POOL_CHECKEDOUT._value.get() == 1.0
    finally:
        conn.close()

    resp_idle = await client.get(
        "/metrics",
        headers={"Authorization": f"Bearer {settings.metrics_secret}"},
    )
    assert resp_idle.status_code == 200
    assert "db_pool_checkedout 0.0" in resp_idle.text
    assert DB_POOL_CHECKEDOUT._value.get() == 0.0
    fake_pool.dispose()


def test_db_pool_checkout_and_checkin_hooks_update_gauges():
    from sqlalchemy.pool import QueuePool

    import app.database as database_module
    from app.metrics import DB_POOL_CHECKEDOUT, DB_POOL_MAX_OVERFLOW, DB_POOL_SIZE

    class _DummyConn:
        def rollback(self):
            return None

        def close(self):
            return None

    fake_pool = QueuePool(_DummyConn, pool_size=2, max_overflow=3)
    database_module.attach_pool_metric_listeners(fake_pool, target_pool=fake_pool)

    conns = [fake_pool.connect() for _ in range(4)]
    try:
        assert DB_POOL_SIZE._value.get() == 2.0
        assert DB_POOL_MAX_OVERFLOW._value.get() == 3.0
        assert DB_POOL_CHECKEDOUT._value.get() == 4.0

        conns.pop().close()
        assert DB_POOL_CHECKEDOUT._value.get() == 3.0
    finally:
        for conn in conns:
            conn.close()

    assert DB_POOL_CHECKEDOUT._value.get() == 0.0
    fake_pool.dispose()
