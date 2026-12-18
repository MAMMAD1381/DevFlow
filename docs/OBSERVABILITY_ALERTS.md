# Observability & Alerting Thresholds

Prometheus evaluates metric alerting rules defined in `prometheus/alert_rules.yml` every `15s`, while **Grafana Alerting** (`grafana/provisioning/alerting/alerting.yml`) handles interactive rules, notification routing, and delivery (wired locally to **Mailpit** via `mailpit:1025`).

## Alert Thresholds

| Alert Name | Metric / Condition | Threshold & Window | Severity | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| `DevFlowTargetDown` | `up{job="devflow"} == 0` | `1m` | `critical` | API container is down, unreachable from Prometheus, or `/metrics` auth is misconfigured. |
| `HighHttp5xxRate` | `sum(rate(http_requests_total{status=~"5.."}[5m])) / sum(rate(http_requests_total[5m]))` | `> 0.05` (5%) for `2m` | `critical` | Sustained server-side failures affecting users (exceptions, broken DB/Redis dependencies). |
| `SlowHttpRequestsP95` | `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[5m])))` | `> 1.0s` for `5m` | `warning` | Tail latency degradation before timeouts cascade. |
| `DbPoolHighUtilization` | `db_pool_checkedout / (db_pool_size + db_pool_max_overflow)` | `> 0.8` (80%) for `2m` | `warning` | Early warning before request handlers block waiting for SQLAlchemy pool + overflow slots. |
| `DbPoolExhausted` | `db_pool_checkedout / (db_pool_size + db_pool_max_overflow)` | `>= 1.0` (100%) for `1m` | `critical` | All primary and overflow pool connections checked out; requests may block or time out. |

## Log Aggregation (Loki + Promtail)

Promtail tails Docker Compose container stdout via `/var/run/docker.sock` (`loki/promtail-config.yml`) and pushes streams to Loki (`http://loki:3100`).
- **Stream labels (low cardinality only):** `compose_service`, `container`, `stream`, `service`, `level`, `environment`.
- **Parsed JSON body fields (queried with `| json`):** `request_id`, `trace_id`, `span_id`, `message`, `extra`.
- **Retention:** `168h` (7 days) persisted in the `devflow-loki-data` Docker volume.

Example Grafana Explore (LogQL) query to follow a single request or trace across `app` and `worker`:

```logql
{compose_service=~"app|worker"} | json | trace_id="<32-hex-trace-id>"
```

## RabbitMQ Metrics (`rabbitmq_prometheus`)

`rabbitmq` enables `rabbitmq_prometheus` via `rabbitmq/enabled_plugins` and exposes Prometheus metrics internally on `rabbitmq:15692/metrics` (scraped by Prometheus job `rabbitmq`).

- **Queue backlog:** `rabbitmq_queue_messages_ready` and `rabbitmq_queue_messages_unacked` (for `devflow_notifications`).
- **Consumer health:** `rabbitmq_queue_consumers` (drops to `0` if `worker` stops or disconnects).
- **Throughput:** `rate(rabbitmq_channel_messages_published_total[1m])` vs `rate(rabbitmq_channel_messages_acked_total[1m])`.

## Continuous Profiling (`Pyroscope`)

`app/profiling.py` optionally initializes `pyroscope-io` in `app` and `worker` when `PYROSCOPE_SERVER_ADDRESS` is set (disabled by default; enabled via `docker-compose.profiling.yml` + `--profile profiling`). Inspect Python function flamegraphs inside Grafana **Explore -> Pyroscope** (`http://pyroscope:4040`).

## PostgreSQL & Redis Exporters (`postgres-exporter`, `redis-exporter`)

- **PostgreSQL (`postgres-exporter:9187`):** Scraped by Prometheus job `postgres`. Exposes server-wide active connections (`pg_stat_database_numbackends`) vs `pg_settings_max_connections`, buffer cache hit ratio (`pg_stat_database_blks_hit` / `pg_stat_database_blks_read`), lock modes (`pg_locks_count`), commits vs rollbacks, and per-table sequential vs index scans (`pg_stat_user_tables_seq_scan`, `pg_stat_user_tables_idx_scan`).
- **Redis (`redis-exporter:9121`):** Scraped by Prometheus job `redis`. Exposes command throughput (`redis_commands_processed_total`), memory usage (`redis_memory_used_bytes`), key count (`redis_db_keys`), and connected clients (`redis_connected_clients`).
- **Grafana Dashboards:** Provisioned in `grafana/provisioning/dashboards/devflow.json` (**DevFlow - API & Runtime**, including `2xx`/`429`/`4xx`/`5xx`, per-route `p95`, Python CPU/RSS, DB pool, and Loki warning/error logs) and `grafana/provisioning/dashboards/devflow-infra.json` (**DevFlow - Data & Broker Infra** for Postgres, Redis, and RabbitMQ).

## Triage Steps When an Alert Fires

1. **Check firing alerts & emails:** Open Grafana **Alerting** (`http://localhost:3000`) or Prometheus Alerts (`http://localhost:9090/alerts`), and inspect captured alert emails in **Mailpit** (`http://localhost:8025` / configured `MAILPIT_UI_PORT`).
2. **Correlate metrics, logs & traces:** Open Grafana (`http://localhost:3000`) -> **Explore** -> select **Loki**, filter `{compose_service="app", level="ERROR"}`, and click **View in Tempo** next to `trace_id` (requires the `tracing` profile / Tempo running) to view the full API -> DB -> RabbitMQ -> Worker waterfall.
3. **Inspect DB pool pressure:** Compare `db_pool_checkedout` vs `db_pool_size + db_pool_max_overflow` (`5` base + `10` overflow = `15` per replica by default) and check slow queries or long-held transactions.
4. **Configure external paging (production):** Add a Telegram, Slack, PagerDuty, or production SMTP contact point inside Grafana **Alerting -> Contact points** (or provision it in `grafana/provisioning/alerting/alerting.yml`).
