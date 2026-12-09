from uuid import UUID


async def test_valid_client_request_id_is_preserved(client):
    resp = await client.get(
        "/health/live",
        headers={"x-request-id": "req-123_ABC.01"},
    )
    assert resp.status_code == 200
    assert resp.headers["x-request-id"] == "req-123_ABC.01"


async def test_invalid_or_overlong_request_id_is_replaced_with_uuid(client):
    for bad_value in ("bad value with spaces", "x" * 65, "inject;foo=bar"):
        resp = await client.get(
            "/health/live",
            headers={"x-request-id": bad_value},
        )
        assert resp.status_code == 200
        returned = resp.headers["x-request-id"]
        assert returned != bad_value
        UUID(returned)


async def test_outer_rejections_preserve_request_id_header(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "rate_limit_auth_requests", 1)

    first = await client.post(
        "/api/v1/auth/login",
        json={"email": "a@b.com", "password": "wrong"},
        headers={"x-request-id": "req-first-ok"},
    )
    assert first.status_code != 429

    rate_limited = await client.post(
        "/api/v1/auth/login",
        json={"email": "a@b.com", "password": "wrong"},
        headers={"x-request-id": "req-outer-429"},
    )
    assert rate_limited.status_code == 429
    assert rate_limited.headers["x-request-id"] == "req-outer-429"

    too_large = await client.post(
        "/api/v1/auth/signup",
        json={"padding": "x" * 2_000_000},
        headers={"x-request-id": "req-outer-413"},
    )
    assert too_large.status_code == 413
    assert too_large.headers["x-request-id"] == "req-outer-413"


async def test_websocket_scope_propagates_and_resets_request_id_var():
    from app.logging_config import request_id_var
    from app.middleware.request_id import RequestIdMiddleware

    observed = []

    async def _ws_app(scope, receive, send):
        observed.append(request_id_var.get())

    wrapped = RequestIdMiddleware(_ws_app)
    before = request_id_var.get()

    async def _receive():
        return {"type": "websocket.connect"}

    async def _send(message):
        return None

    await wrapped(
        {
            "type": "websocket",
            "path": "/ws/notifications",
            "headers": [(b"x-request-id", b"ws-req-123")],
        },
        _receive,
        _send,
    )

    assert observed == ["ws-req-123"]
    assert request_id_var.get() == before
