from pathlib import Path


def test_prometheus_config_wires_alert_rules_and_alertmanager():
    prom_yml = Path("prometheus.yml").read_text(encoding="utf-8")
    assert "/etc/prometheus/alert_rules.yml" in prom_yml
    assert "alertmanager:9093" in prom_yml

    rules = Path("prometheus/alert_rules.yml").read_text(encoding="utf-8")
    for expected_alert in (
        "DevFlowTargetDown",
        "HighHttp5xxRate",
        "SlowHttpRequestsP95",
        "DbPoolHighUtilization",
        "DbPoolExhausted",
    ):
        assert expected_alert in rules

    for expected_metric in (
        "http_requests_total",
        "http_request_duration_seconds_bucket",
        "db_pool_checkedout",
        "db_pool_size",
    ):
        assert expected_metric in rules


def test_alertmanager_config_defines_default_route_and_receiver():
    am_yml = Path("alertmanager/alertmanager.yml").read_text(encoding="utf-8")
    assert "receiver: devflow-default" in am_yml
    assert "name: devflow-default" in am_yml


def test_loki_and_promtail_configs_are_wired():
    loki_yml = Path("loki/loki-config.yml").read_text(encoding="utf-8")
    assert "http_listen_port: 3100" in loki_yml
    assert "store: tsdb" in loki_yml
    assert "retention_enabled: true" in loki_yml

    promtail_yml = Path("loki/promtail-config.yml").read_text(encoding="utf-8")
    assert "http://loki:3100/loki/api/v1/push" in promtail_yml
    assert "docker_sd_configs:" in promtail_yml
    assert "trace_id: trace_id" in promtail_yml


def test_grafana_provisions_loki_alongside_default_prometheus():
    ds_yml = Path("grafana/provisioning/datasources/datasource.yml").read_text(
        encoding="utf-8"
    )
    assert "type: prometheus" in ds_yml
    assert "isDefault: true" in ds_yml
    assert "type: loki" in ds_yml
    assert "http://loki:3100" in ds_yml


def test_compose_includes_loki_promtail_and_alertmanager():
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    for service in ("alertmanager:", "loki:", "promtail:", "devflow-loki-data:"):
        assert service in compose
    assert "./prometheus/alert_rules.yml:/etc/prometheus/alert_rules.yml:ro" in compose


def test_alert_thresholds_doc_covers_required_scenarios():
    doc = Path("docs/OBSERVABILITY_ALERTS.md").read_text(encoding="utf-8")
    assert "DbPoolExhausted" in doc
    assert "HighHttp5xxRate" in doc
    assert "SlowHttpRequestsP95" in doc
    assert "Loki" in doc
