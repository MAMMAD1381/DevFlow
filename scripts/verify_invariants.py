"""Verify Phase B (Nginx/Headers) & Phase C (Abuse/WS/Race) security invariants.

Uses Python standard library only so it runs identically via ``uv run python``
locally (Control Panel or CLI) and via ``python3`` in GitHub Actions CI.

Examples:
    uv run python scripts/verify_invariants.py --suite all
    python3 scripts/verify_invariants.py --suite ci --base-url http://127.0.0.1:80
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import http.client
import json
import os
import struct
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from contextlib import suppress
from uuid import uuid4


def _http_request(
    base_url: str,
    method: str,
    path: str,
    *,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict[str, str], bytes]:
    req_headers = dict(headers or {})
    url = f"{base_url.rstrip('/')}{path}"
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, hdrs, resp.read()
    except urllib.error.HTTPError as exc:
        hdrs = {k.lower(): v for k, v in exc.headers.items()}
        return exc.code, hdrs, exc.read()


def _json_request(
    base_url: str,
    method: str,
    path: str,
    payload: dict[str, object] | None = None,
    *,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, object]]:
    req_headers = dict(headers or {})
    data: bytes | None = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    code, hdrs, raw = _http_request(
        base_url, method, path, body=data, headers=req_headers
    )
    parsed: dict[str, object] = {}
    if raw:
        with suppress(json.JSONDecodeError):
            obj = json.loads(raw.decode("utf-8", errors="replace"))
            if isinstance(obj, dict):
                parsed = obj
    return code, hdrs, parsed


def _run_cmd(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if check and res.returncode != 0:
        raise RuntimeError(
            f"Command {' '.join(cmd)} failed ({res.returncode}): "
            f"{res.stderr.strip() or res.stdout.strip()}"
        )
    return res


def _get_app_runtime_settings() -> dict[str, object]:
    snippet = (
        "import json; from app.config import settings; "
        "print(json.dumps({"
        "'rate_limit_enabled': settings.rate_limit_enabled, "
        "'rate_limit_auth_requests': settings.rate_limit_auth_requests, "
        "'ws_max_connections_per_user': settings.ws_max_connections_per_user"
        "}))"
    )
    res = _run_cmd(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "app",
            "/app/.venv/bin/python",
            "-c",
            snippet,
        ]
    )
    parsed = json.loads(res.stdout.strip().splitlines()[-1])
    assert isinstance(parsed, dict)
    return parsed


def _redis_clear_rl_keys() -> None:
    shell_cmd = (
        'keys=$(redis-cli KEYS "rl:*"); '
        'if [ -n "$keys" ]; then redis-cli DEL $keys >/dev/null; fi'
    )
    _run_cmd(["docker", "compose", "exec", "-T", "redis", "sh", "-c", shell_cmd])


def _redis_get_auth_key_cards() -> dict[str, int]:
    res = _run_cmd(
        ["docker", "compose", "exec", "-T", "redis", "redis-cli", "KEYS", "rl:auth:*"]
    )
    cards: dict[str, int] = {}
    for raw_key in res.stdout.splitlines():
        key = raw_key.strip()
        if not key:
            continue
        card_res = _run_cmd(
            ["docker", "compose", "exec", "-T", "redis", "redis-cli", "ZCARD", key]
        )
        cards[key] = int(card_res.stdout.strip() or "0")
    return cards


async def _ws_connect(
    base_url: str, path: str = "/ws/notifications"
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    parsed = urllib.parse.urlparse(base_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if parsed.scheme == "https":
        raise RuntimeError("verify_invariants WS helper expects plain http:// base URL")

    reader, writer = await asyncio.open_connection(host, port)
    sec_key = base64.b64encode(os.urandom(16)).decode("ascii")
    handshake = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {sec_key}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "\r\n"
    ).encode("ascii")
    writer.write(handshake)
    await writer.drain()

    raw_hdr = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5.0)
    status_line = raw_hdr.decode("latin-1").splitlines()[0]
    if "101" not in status_line:
        writer.close()
        raise AssertionError(f"Expected WebSocket 101 handshake, got: {status_line}")
    return reader, writer


async def _ws_send_frame(
    writer: asyncio.StreamWriter, opcode: int, payload: bytes
) -> None:
    first_byte = 0x80 | (opcode & 0x0F)
    length = len(payload)
    mask_key = os.urandom(4)
    if length <= 125:
        header = bytes([first_byte, 0x80 | length])
    elif length <= 65535:
        header = bytes([first_byte, 0x80 | 126]) + struct.pack("!H", length)
    else:
        header = bytes([first_byte, 0x80 | 127]) + struct.pack("!Q", length)
    masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
    writer.write(header + mask_key + masked)
    await writer.drain()


async def _ws_send_json(
    writer: asyncio.StreamWriter, payload: dict[str, object]
) -> None:
    raw = json.dumps(payload).encode("utf-8")
    await _ws_send_frame(writer, 0x1, raw)


async def _ws_close(writer: asyncio.StreamWriter, code: int = 1000) -> None:
    with suppress(Exception):
        await _ws_send_frame(writer, 0x8, struct.pack("!H", code))
    with suppress(Exception):
        writer.close()


async def _ws_read_close_code(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    timeout: float = 4.0,
) -> int:
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError("Timed out waiting for WebSocket close frame")
        hdr = await asyncio.wait_for(reader.readexactly(2), timeout=remaining)
        opcode = hdr[0] & 0x0F
        masked = bool(hdr[1] & 0x80)
        length = hdr[1] & 0x7F
        if length == 126:
            length = struct.unpack("!H", await reader.readexactly(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", await reader.readexactly(8))[0]
        mask = await reader.readexactly(4) if masked else b""
        data = await reader.readexactly(length)
        if masked:
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        if opcode == 0x8:
            if len(data) < 2:
                raise AssertionError("Received WebSocket close frame without code")
            return int(struct.unpack("!H", data[:2])[0])
        if opcode == 0x9:
            await _ws_send_frame(writer, 0xA, data)


async def _signup_probe_user(base_url: str) -> tuple[str, str]:
    suffix = uuid4().hex[:10]
    email = f"prb_{suffix}@example.com"
    payload: dict[str, object] = {
        "username": f"prb_{suffix}",
        "email": email,
        "password": "ProbePassword123!",
    }
    code, _, data = await asyncio.to_thread(
        _json_request, base_url, "POST", "/api/v1/auth/signup", payload
    )
    if code != 202:
        raise AssertionError(f"Probe user signup failed with HTTP {code}: {data}")

    probe_otp = "123456"
    patch_otp_script = r"""
import asyncio, json, sys
from app.redis import close_redis, ensure_redis
from app.service.otp import hash_otp

async def main(email_addr: str, code_val: str) -> None:
    redis = await ensure_redis()
    if redis is None:
        raise RuntimeError("Redis unavailable inside app container")
    try:
        key = f"pending_signup:{email_addr.lower()}"
        raw = await redis.get(key)
        if not raw:
            raise RuntimeError(f"Missing Redis key {key}")
        state = json.loads(raw)
        state["otp_hash"] = hash_otp("signup", email_addr.lower(), code_val)
        ttl = await redis.ttl(key)
        await redis.set(key, json.dumps(state), ex=max(60, int(ttl) if ttl and ttl > 0 else 600))
    finally:
        await close_redis()

asyncio.run(main(sys.argv[1], sys.argv[2]))
"""
    await asyncio.to_thread(
        _run_cmd,
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "app",
            "/app/.venv/bin/python",
            "-c",
            patch_otp_script,
            email,
            probe_otp,
        ],
    )

    v_code, _, v_data = await asyncio.to_thread(
        _json_request,
        base_url,
        "POST",
        "/api/v1/auth/signup/verify",
        {"email": email, "code": probe_otp},
    )
    if v_code != 200:
        raise AssertionError(
            f"Probe user signup verify failed with HTTP {v_code}: {v_data}"
        )
    return str(v_data["access_token"]), str(v_data["refresh_token"])


async def _delete_probe_user(base_url: str, access_token: str) -> None:
    await asyncio.to_thread(
        _http_request,
        base_url,
        "DELETE",
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )


def check_nginx(base_url: str) -> None:
    print("[nginx] Checking Nginx route isolation, request ID, and security headers...")
    code, hdrs, _ = _http_request(base_url, "GET", "/health/live")
    assert code == 200, f"Expected 200 for /health/live, got {code}"
    assert hdrs.get("x-request-id"), "Missing x-request-id on /health/live"

    code, hdrs, _ = _http_request(base_url, "GET", "/")
    assert code == 200, f"Expected 200 for /, got {code}"
    server_hdr = hdrs.get("server", "")
    assert server_hdr == "nginx", f"Unexpected Server header: {server_hdr!r}"
    for hdr in (
        "x-content-type-options",
        "x-frame-options",
        "referrer-policy",
        "permissions-policy",
        "content-security-policy",
    ):
        assert hdrs.get(hdr), f"Missing security header {hdr!r} on /"

    for blocked in ("/metrics", "/docs", "/redoc", "/openapi.json"):
        b_code, _, b_body = _http_request(base_url, "GET", blocked)
        assert b_code == 404, f"Expected 404 for {blocked}, got {b_code}"
        text = b_body.decode("utf-8", errors="replace")
        assert "http_requests_total" not in text
        assert '"openapi"' not in text
    print("[PASS] Nginx isolation, Server token hiding, and security headers verified.")


def check_c2_body_limits(base_url: str) -> None:
    print("[c2] Checking 413 payload limits (Nginx edge + direct app chunked/CL)...")
    oversized = b"{" + (b" " * 1_048_600) + b"}"
    edge_code, _, _ = _http_request(
        base_url,
        "POST",
        "/api/v1/auth/login",
        body=oversized,
        headers={"Content-Type": "application/json"},
    )
    assert edge_code == 413, f"Expected Nginx edge 413, got {edge_code}"

    probe_script = r"""
import http.client, json

def check_cl():
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=10)
    conn.request(
        "POST",
        "/api/v1/auth/login",
        body=b"x" * 1_048_580,
        headers={"Content-Type": "application/json"},
    )
    resp = conn.getresponse()
    raw = resp.read().decode()
    req_id = resp.getheader("x-request-id")
    conn.close()
    assert resp.status == 413, f"CL status {resp.status}: {raw}"
    assert json.loads(raw)["detail"] == "request body too large"
    assert req_id, "Missing x-request-id on Content-Length 413"

def check_chunked():
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=10)
    conn.putrequest("POST", "/api/v1/auth/login")
    conn.putheader("Content-Type", "application/json")
    conn.putheader("Transfer-Encoding", "chunked")
    conn.endheaders()
    chunk = b"a" * 65536
    chunk_hdr = f"{len(chunk):x}\r\n".encode()
    try:
        for _ in range(18):
            conn.send(chunk_hdr + chunk + b"\r\n")
        conn.send(b"0\r\n\r\n")
    except (BrokenPipeError, ConnectionResetError):
        pass
    resp = conn.getresponse()
    raw = resp.read().decode()
    req_id = resp.getheader("x-request-id")
    conn.close()
    assert resp.status == 413, f"Chunked status {resp.status}: {raw}"
    assert json.loads(raw)["detail"] == "request body too large"
    assert req_id, "Missing x-request-id on chunked 413"

check_cl()
check_chunked()
print("direct-app 413 CL + chunked ok")
"""
    res = _run_cmd(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "app",
            "/app/.venv/bin/python",
            "-c",
            probe_script,
        ]
    )
    print(f"[PASS] {res.stdout.strip()} (edge=413).")


async def check_c3_websocket(base_url: str) -> None:
    print("[c3] Checking WebSocket invalid-auth (4001) and max-connections (4008)...")
    runtime = _get_app_runtime_settings()
    max_conns = int(str(runtime["ws_max_connections_per_user"]))

    _redis_clear_rl_keys()
    access_token: str | None = None
    open_sockets: list[tuple[asyncio.StreamReader, asyncio.StreamWriter]] = []
    try:
        bad_r, bad_w = await _ws_connect(base_url)
        try:
            await _ws_send_json(bad_w, {"type": "auth", "token": "not.a.valid.jwt"})
            bad_code = await _ws_read_close_code(bad_r, bad_w)
            assert bad_code == 4001, f"Expected WS close 4001, got {bad_code}"
        finally:
            await _ws_close(bad_w)

        access_token, _ = await _signup_probe_user(base_url)
        _redis_clear_rl_keys()
        for idx in range(max_conns):
            r, w = await _ws_connect(base_url)
            open_sockets.append((r, w))
            await _ws_send_json(w, {"type": "auth", "token": access_token})
            with suppress(TimeoutError):
                hdr = await asyncio.wait_for(r.readexactly(2), timeout=0.15)
                raise AssertionError(
                    f"Socket #{idx + 1}/{max_conns} closed unexpectedly: {hdr!r}"
                )

        extra_r, extra_w = await _ws_connect(base_url)
        try:
            await _ws_send_json(extra_w, {"type": "auth", "token": access_token})
            extra_code = await _ws_read_close_code(extra_r, extra_w)
            assert extra_code == 4008, f"Expected WS close 4008, got {extra_code}"
        finally:
            await _ws_close(extra_w)
    finally:
        for _, w in open_sockets:
            await _ws_close(w)
        if access_token is not None:
            await _delete_probe_user(base_url, access_token)
        _redis_clear_rl_keys()

    print(
        f"[PASS] WebSocket auth rejection (4001) and {max_conns}+1 cap (4008) verified."
    )


async def check_c4_refresh_race(base_url: str) -> None:
    print("[c4] Checking concurrent refresh token race and family revocation...")
    runtime = _get_app_runtime_settings()
    auth_limit = int(str(runtime["rate_limit_auth_requests"]))
    _redis_clear_rl_keys()
    access_token, refresh_token = await _signup_probe_user(base_url)
    # 2-step OTP signup uses 2 auth calls; reset bucket for the 3+1 race.
    _redis_clear_rl_keys()
    try:
        parsed = urllib.parse.urlparse(base_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80

        def _do_refresh(tok: str) -> tuple[int, dict[str, object]]:
            conn = http.client.HTTPConnection(host, port, timeout=10)
            try:
                body = json.dumps({"refresh_token": tok}).encode("utf-8")
                conn.request(
                    "POST",
                    "/api/v1/auth/refresh",
                    body=body,
                    headers={"Content-Type": "application/json"},
                )
                resp = conn.getresponse()
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw) if raw else {}
                return resp.status, data if isinstance(data, dict) else {}
            finally:
                conn.close()

        results = await asyncio.gather(
            *[asyncio.to_thread(_do_refresh, refresh_token) for _ in range(3)]
        )
        winners = [data for code, data in results if code == 200]
        losers = [code for code, _ in results if code == 401]
        assert len(winners) == 1 and len(losers) == 2, (
            f"Expected strictly 1 winner (200) and 2 losers (401), got {results}"
        )

        if auth_limit < 4:
            _redis_clear_rl_keys()
        winner_refresh = str(winners[0]["refresh_token"])
        replay_code, replay_data = await asyncio.to_thread(_do_refresh, winner_refresh)
        assert replay_code == 401, (
            f"Expected 401 after family revocation, got {replay_code}: {replay_data}"
        )
    finally:
        await _delete_probe_user(base_url, access_token)
        _redis_clear_rl_keys()

    print("[PASS] Concurrent refresh race yielded 1 winner and revoked token family.")


def check_c1_rate_limit(base_url: str) -> None:
    print("[c1] Checking Redis sliding-window rate limit (429 + Retry-After)...")
    runtime = _get_app_runtime_settings()
    if not runtime["rate_limit_enabled"]:
        raise AssertionError(
            "RATE_LIMIT_ENABLED is False; switch to Validation or Normal Mode first."
        )
    auth_limit = int(str(runtime["rate_limit_auth_requests"]))

    _redis_clear_rl_keys()
    try:
        payload: dict[str, object] = {
            "email": "ratelimit-probe@example.com",
            "password": "wrongpassword123",
        }
        for i in range(auth_limit):
            code, _, data = _json_request(
                base_url, "POST", "/api/v1/auth/login", payload
            )
            assert code == 401, (
                f"Expected 401 before limit ({i + 1}/{auth_limit}), got {code}: {data}"
            )

        rl_code, rl_hdrs, rl_data = _json_request(
            base_url, "POST", "/api/v1/auth/login", payload
        )
        assert rl_code == 429, (
            f"Expected 429 at request {auth_limit + 1}, got {rl_code}"
        )
        assert rl_hdrs.get("x-request-id"), "Missing x-request-id on 429 response"
        retry_after = int(rl_hdrs.get("retry-after", "0"))
        assert retry_after >= 1, f"Expected Retry-After >= 1, got {rl_hdrs!r}"
        assert rl_data.get("detail") == "rate limit exceeded"

        cards = _redis_get_auth_key_cards()
        assert any(count == auth_limit for count in cards.values()), (
            f"Expected Redis rl:auth:* ZCARD={auth_limit}, got {cards}"
        )
    finally:
        _redis_clear_rl_keys()

    print(
        f"[PASS] Auth rate limit ({auth_limit}/window -> 429 + Retry-After) "
        "verified and Redis cleaned."
    )


async def _run_suite(suite: str, base_url: str) -> None:
    if suite in ("nginx", "all", "ci"):
        check_nginx(base_url)
    if suite in ("c2", "all", "ci"):
        check_c2_body_limits(base_url)
    if suite in ("c3", "all", "ci"):
        await check_c3_websocket(base_url)
    if suite in ("c4", "all", "ci"):
        await check_c4_refresh_race(base_url)
    if suite in ("c1", "all", "ci"):
        check_c1_rate_limit(base_url)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--suite",
        choices=["all", "ci", "nginx", "c1", "c2", "c3", "c4"],
        default="all",
    )
    parser.add_argument("--base-url", default="http://127.0.0.1")
    args = parser.parse_args()

    try:
        asyncio.run(_run_suite(args.suite, args.base_url))
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"\n=== Suite '{args.suite}' passed all invariants ===")


if __name__ == "__main__":
    main()
