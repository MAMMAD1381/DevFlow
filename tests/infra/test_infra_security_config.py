from pathlib import Path


def test_nginx_does_not_expose_metrics_or_docs_routes():
    nginx_conf = Path("nginx/nginx.conf").read_text(encoding="utf-8")
    assert "location /metrics" not in nginx_conf
    assert "location /docs" not in nginx_conf
    assert "location /openapi.json" not in nginx_conf
    assert "location /api/" in nginx_conf
    assert "location /words" not in nginx_conf
    assert "location /admin" not in nginx_conf


def test_prometheus_uses_credentials_file_without_hardcoded_secret():
    prom_yml = Path("prometheus.yml").read_text(encoding="utf-8")
    assert "bearer_token:" not in prom_yml
    assert "long_ass_health_check_secret" not in prom_yml
    assert "credentials_file: /tmp/metrics_token" in prom_yml


def test_grafana_anonymous_admin_disabled_and_password_not_hardcoded():
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "GF_AUTH_ANONYMOUS_ENABLED=false" in compose
    assert "GF_AUTH_ANONYMOUS_ENABLED=true" not in compose
    assert "GF_AUTH_ANONYMOUS_ORG_ROLE=Admin" not in compose
    assert "GF_SECURITY_ADMIN_PASSWORD=admin" not in compose
    assert "${GRAFANA_ADMIN_PASSWORD" in compose


def test_token_storage_adr_exists_and_covers_tradeoffs():
    adr = Path("docs/ADR-token-storage.md").read_text(encoding="utf-8")
    assert "localStorage" in adr
    assert "httpOnly" in adr
    assert "CSRF" in adr
