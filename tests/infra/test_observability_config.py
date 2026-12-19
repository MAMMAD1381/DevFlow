from pathlib import Path


def test_prometheus_config_wires_alert_rules_without_alertmanager():
    prom_yml = Path("prometheus.yml").read_text(encoding="utf-8")
    assert "/etc/prometheus/alert_rules.yml" in prom_yml
    assert "alertmanager" not in prom_yml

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
        "db_pool_max_overflow",
    ):
        assert expected_metric in rules
    assert "db_pool_size + db_pool_max_overflow" in rules

    dashboard = Path("grafana/provisioning/dashboards/devflow.json").read_text(
        encoding="utf-8"
    )
    assert "db_pool_size + db_pool_max_overflow" in dashboard


def test_grafana_provisions_mailpit_alerting_contact_point():
    alerting_yml = Path("grafana/provisioning/alerting/alerting.yml").read_text(
        encoding="utf-8"
    )
    assert "name: DevFlow Mailpit" in alerting_yml
    assert "type: email" in alerting_yml
    assert "alerts@devflow.local" in alerting_yml
    assert "receiver: DevFlow Mailpit" in alerting_yml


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


def test_tempo_replaces_jaeger_and_wires_grafana_correlation():
    tempo_yml = Path("tempo/tempo.yaml").read_text(encoding="utf-8")
    assert "http_listen_port: 3200" in tempo_yml
    assert "0.0.0.0:4318" in tempo_yml
    assert "block_retention: 168h" in tempo_yml
    assert "/var/tempo/blocks" in tempo_yml

    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "jaeger:" not in compose
    assert "tempo:" in compose
    assert "devflow-tempo-data:/var/tempo" in compose

    val_compose = Path("docker-compose.validation.yml").read_text(encoding="utf-8")
    assert "http://jaeger:4318" not in val_compose
    assert "http://tempo:4318" in val_compose

    ds_yml = Path("grafana/provisioning/datasources/datasource.yml").read_text(
        encoding="utf-8"
    )
    assert "type: tempo" in ds_yml
    assert "http://tempo:3200" in ds_yml
    assert "derivedFields:" in ds_yml
    assert "tracesToLogsV2:" in ds_yml
    assert "datasourceUid: tempo" in ds_yml
    assert "datasourceUid: loki" in ds_yml

    panel_py = Path("scripts/control_panel.py").read_text(encoding="utf-8")
    assert "jaeger" not in panel_py
    assert '"tempo"' in panel_py


def test_compose_wires_grafana_smtp_to_mailpit_and_drops_alertmanager():
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "alertmanager:" not in compose
    assert "GF_SMTP_ENABLED=true" in compose
    assert "GF_SMTP_HOST=mailpit:1025" in compose
    assert "grafana/grafana:latest" in compose
    assert "GF_INSTALL_PLUGINS" not in compose
    for service in (
        "loki:",
        "promtail:",
        "tempo:",
        "pyroscope:",
        "postgres-exporter:",
        "redis-exporter:",
        "devflow-loki-data:",
        "devflow-grafana-data:",
        "devflow-tempo-data:",
        "devflow-pyroscope-data:",
    ):
        assert service in compose
    assert "./prometheus/alert_rules.yml:/etc/prometheus/alert_rules.yml:ro" in compose
    assert "./rabbitmq/enabled_plugins:/etc/rabbitmq/enabled_plugins:ro" in compose


def test_pyroscope_profiling_lab_is_wired():
    profiling_compose = Path("docker-compose.profiling.yml").read_text(encoding="utf-8")
    assert "PYROSCOPE_SERVER_ADDRESS: http://pyroscope:4040" in profiling_compose

    ds_yml = Path("grafana/provisioning/datasources/datasource.yml").read_text(
        encoding="utf-8"
    )
    assert "type: grafana-pyroscope-datasource" in ds_yml
    assert "http://pyroscope:4040" in ds_yml


def test_rabbitmq_prometheus_is_enabled_scraped_and_graphed():
    plugins = Path("rabbitmq/enabled_plugins").read_text(encoding="utf-8")
    assert "rabbitmq_management" in plugins
    assert "rabbitmq_prometheus" in plugins

    prom_yml = Path("prometheus.yml").read_text(encoding="utf-8")
    assert 'job_name: "rabbitmq"' in prom_yml
    assert "rabbitmq:15692" in prom_yml

    infra_dashboard = Path(
        "grafana/provisioning/dashboards/devflow-infra.json"
    ).read_text(encoding="utf-8")
    for metric in (
        "rabbitmq_queue_messages_ready",
        "rabbitmq_queue_messages_unacked",
        "rabbitmq_queue_consumers",
        "rabbitmq_channel_messages_published_total",
        "rabbitmq_channel_messages_acked_total",
    ):
        assert metric in infra_dashboard


def test_postgres_and_redis_exporters_are_scraped_and_graphed():
    prom_yml = Path("prometheus.yml").read_text(encoding="utf-8")
    assert 'job_name: "postgres"' in prom_yml
    assert "postgres-exporter:9187" in prom_yml
    assert 'job_name: "redis"' in prom_yml
    assert "redis-exporter:9121" in prom_yml

    api_dashboard = Path("grafana/provisioning/dashboards/devflow.json").read_text(
        encoding="utf-8"
    )
    for expr in (
        "http_requests_total",
        "http_request_duration_seconds_bucket",
        "process_cpu_seconds_total",
        "process_resident_memory_bytes",
        "compose_service",
    ):
        assert expr in api_dashboard

    infra_dashboard = Path(
        "grafana/provisioning/dashboards/devflow-infra.json"
    ).read_text(encoding="utf-8")
    for metric in (
        "pg_stat_database_numbackends",
        "pg_stat_user_tables_idx_scan",
        "pg_stat_user_tables_seq_scan",
        "pg_locks_count",
        "redis_commands_processed_total",
        "redis_memory_used_bytes",
        "redis_db_keys",
    ):
        assert metric in infra_dashboard


def test_alert_thresholds_doc_covers_required_scenarios():
    doc = Path("docs/OBSERVABILITY_ALERTS.md").read_text(encoding="utf-8")
    assert "DbPoolExhausted" in doc
    assert "HighHttp5xxRate" in doc
    assert "SlowHttpRequestsP95" in doc
    assert "Grafana" in doc
    assert "Mailpit" in doc
    assert "Loki" in doc
    assert "Tempo" in doc
    assert "Pyroscope" in doc
    assert "rabbitmq_queue_messages_ready" in doc
    assert "postgres-exporter" in doc
    assert "redis-exporter" in doc


def test_compose_worker_smtp_defaults_to_mailpit_and_allows_env_override():
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "SMTP_HOST: ${SMTP_HOST:-mailpit}" in compose
    assert "SMTP_PORT: ${SMTP_PORT:-1025}" in compose
    assert "SMTP_USE_TLS: ${SMTP_USE_TLS:-false}" in compose
    assert "SMTP_USE_SSL: ${SMTP_USE_SSL:-false}" in compose
