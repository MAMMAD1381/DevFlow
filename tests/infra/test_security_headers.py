from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app


async def test_security_headers_present_on_api_and_error_responses(client):
    ok_resp = await client.get("/health/live")
    assert ok_resp.status_code == 200
    assert ok_resp.headers["x-content-type-options"] == "nosniff"
    assert ok_resp.headers["x-frame-options"] == "DENY"
    assert ok_resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert (
        ok_resp.headers["permissions-policy"]
        == "camera=(), microphone=(), geolocation=()"
    )
    csp = ok_resp.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp
    assert "base-uri 'self'" in csp
    assert "form-action 'self'" in csp

    err_resp = await client.get("/api/v1/users/me")
    assert err_resp.status_code == 401
    assert err_resp.headers["x-content-type-options"] == "nosniff"
    assert err_resp.headers["x-frame-options"] == "DENY"


async def test_docs_enabled_in_development_and_disabled_in_production():
    dev_app = create_app(
        Settings(
            environment="development",
            secret_key="xK9#mP2$vL8@nQ4!rT7^wZ1&yB5*cD3(",
            health_check_secret="aF4$gH7*jK9!mN2@pQ5^rS8&tU1#wX6%",
            metrics_secret="zC3!vB6@nM9#kL2$jH5%gF8^dS1&aP4*",
            cors_origins="http://localhost:3000",
        )
    )
    async with AsyncClient(
        transport=ASGITransport(app=dev_app), base_url="http://test"
    ) as dev_client:
        assert (await dev_client.get("/docs")).status_code == 200
        assert (await dev_client.get("/openapi.json")).status_code == 200

    prod_app = create_app(
        Settings(
            environment="production",
            secret_key="xK9#mP2$vL8@nQ4!rT7^wZ1&yB5*cD3(",
            health_check_secret="aF4$gH7*jK9!mN2@pQ5^rS8&tU1#wX6%",
            metrics_secret="zC3!vB6@nM9#kL2$jH5%gF8^dS1&aP4*",
            cors_origins="http://localhost:3000",
        )
    )
    async with AsyncClient(
        transport=ASGITransport(app=prod_app), base_url="http://test"
    ) as prod_client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            resp = await prod_client.get(path)
            assert resp.status_code == 404
            assert resp.headers["x-content-type-options"] == "nosniff"


def test_dockerfile_uses_builder_stage_and_non_root_user():
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    assert "AS builder" in dockerfile
    assert "AS runtime" in dockerfile
    assert "USER appuser" in dockerfile
    assert not Path("nginx/certs/devflow.key").exists()
    assert not Path("nginx/certs/devflow.crt").exists()
