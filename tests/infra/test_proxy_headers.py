from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

import app.redis as redis_module
from app.config import settings
from app.middleware.proxy_headers import ProxyHeadersMiddleware


async def test_proxy_headers_trusted_sets_scheme_and_anti_spoof_client_ip(
    monkeypatch,
):
    mini_app = FastAPI()
    mini_app.add_middleware(ProxyHeadersMiddleware)

    @mini_app.get("/inspect")
    async def inspect(request: Request):
        return {
            "scheme": request.url.scheme,
            "client": request.client.host if request.client else None,
        }

    monkeypatch.setattr(settings, "trusted_proxies", "127.0.0.1/32,172.16.0.0/12")

    async with AsyncClient(
        transport=ASGITransport(app=mini_app), base_url="http://test"
    ) as ac:
        resp = await ac.get(
            "/inspect",
            headers={
                "X-Forwarded-Proto": "https",
                "X-Forwarded-For": "9.9.9.9, 203.0.113.10, 172.18.0.5",
            },
        )

    assert resp.status_code == 200
    assert resp.json() == {"scheme": "https", "client": "203.0.113.10"}


async def test_proxy_headers_untrusted_peer_ignores_forwarded_headers(monkeypatch):
    mini_app = FastAPI()
    mini_app.add_middleware(ProxyHeadersMiddleware)

    @mini_app.get("/inspect")
    async def inspect(request: Request):
        return {
            "scheme": request.url.scheme,
            "client": request.client.host if request.client else None,
        }

    monkeypatch.setattr(settings, "trusted_proxies", "172.16.0.0/12")

    async with AsyncClient(
        transport=ASGITransport(app=mini_app), base_url="http://test"
    ) as ac:
        resp = await ac.get(
            "/inspect",
            headers={
                "X-Forwarded-Proto": "https",
                "X-Forwarded-For": "203.0.113.10",
            },
        )

    assert resp.status_code == 200
    assert resp.json() == {"scheme": "http", "client": "127.0.0.1"}


async def test_rate_limit_uses_resolved_client_ip_and_blocks_spoofing(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "trusted_proxies", "127.0.0.1/32,172.16.0.0/12")
    monkeypatch.setattr(settings, "rate_limit_auth_requests", 1)

    r1 = await client.post(
        "/api/v1/auth/login",
        json={"email": "a@b.com", "password": "pw"},
        headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.10, 172.18.0.5"},
    )
    r2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "a@b.com", "password": "pw"},
        headers={"X-Forwarded-For": "8.8.8.8, 203.0.113.11, 172.18.0.5"},
    )
    # Same real client IP (203.0.113.10) with spoofed leftmost IP changed -> 429
    r3 = await client.post(
        "/api/v1/auth/login",
        json={"email": "a@b.com", "password": "pw"},
        headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.10, 172.18.0.5"},
    )

    assert r1.status_code != 429
    assert r2.status_code != 429
    assert r3.status_code == 429
    fake_keys = set(redis_module._redis_state["client"]._data.keys())
    assert "rl:auth:203.0.113.10" in fake_keys
    assert "rl:auth:203.0.113.11" in fake_keys


async def test_proxy_headers_websocket_resolves_trusted_proxy_and_ignores_untrusted(
    monkeypatch,
):
    monkeypatch.setattr(settings, "trusted_proxies", "127.0.0.1/32,172.16.0.0/12")
    seen_scopes = []

    async def _capture_ws(scope, receive, send):
        seen_scopes.append((scope.get("scheme"), scope.get("client")))

    wrapped = ProxyHeadersMiddleware(_capture_ws)

    async def _receive():
        return {"type": "websocket.connect"}

    async def _send(message):
        return None

    trusted_scope = {
        "type": "websocket",
        "scheme": "ws",
        "path": "/ws/notifications",
        "client": ("172.18.0.5", 43210),
        "headers": [
            (b"x-forwarded-proto", b"https"),
            (b"x-forwarded-for", b"9.9.9.9, 203.0.113.10, 172.18.0.5"),
        ],
    }
    untrusted_scope = {
        "type": "websocket",
        "scheme": "ws",
        "path": "/ws/notifications",
        "client": ("198.51.100.7", 43210),
        "headers": [
            (b"x-forwarded-proto", b"https"),
            (b"x-forwarded-for", b"203.0.113.10"),
        ],
    }

    await wrapped(trusted_scope, _receive, _send)
    await wrapped(untrusted_scope, _receive, _send)

    assert seen_scopes[0] == ("wss", ("203.0.113.10", 43210))
    assert seen_scopes[1] == ("ws", ("198.51.100.7", 43210))
