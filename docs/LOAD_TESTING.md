# DevFlow Load Testing, Security Audit & Resilience Report

> **Verification Scope:** Every throughput, latency, error-rate, memory, and alert measurement in this document was recorded from live local runs against the containerized DevFlow stack (Phases A–E of [`docs/VALIDATION_ROADMAP.md`](VALIDATION_ROADMAP.md)). No metrics are extrapolated or estimated.

---

## 1. Environment & Test Topology

- **Workstation Hardware:** Ryzen 5 CPU, 16 GB DDR4 host RAM, Windows + Docker Desktop / WSL2 (`7.446 GiB` container memory ceiling observed in `docker stats`).
- **Compose Services (15 containers with `--profile tracing`):**
  - Core app & data: `app` (FastAPI + Uvicorn), `worker` (`python -m app.worker`), `nginx` (`nginx:alpine` reverse proxy), `frontend` (`nginx` static SPA), `postgres` (`postgres:17-alpine`, `max_connections=100`), `redis` (`redis:7-alpine`), `rabbitmq` (`rabbitmq:3-management-alpine`).
  - Observability & utilities: `prometheus`, `alertmanager`, `loki`, `promtail`, `grafana`, `jaeger` (`jaegertracing/all-in-one:1.60`), `mailpit`, `adminer`. *(Historical run topology: Alertmanager and Jaeger were later replaced by Grafana Alerting and Tempo; recorded benchmark measurements below remain untouched.)*
- **Memory Footprint:** All 15 containers remained active during load runs (no services paused). Idle baseline measured **~657 MiB** (Phase A) and **~758 MiB / 7.446 GiB** in clean benchmark mode (Phase D).
- **Benchmark Hygiene (`docker-compose.validation.yml`):**
  - `SENTRY_DSN=""` and `VITE_SENTRY_DSN=""` to avoid external error quota burn.
  - `OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318` enabled across `app` and `worker`.
  - **Rate-Limit Disclosure:** Throughput runs temporarily set `VALIDATION_RATE_LIMIT_ENABLED=false` (`RATE_LIMIT_ENABLED=False` in `app`) so the `5 req/60s` auth and `60 req/60s` API sliding-window limits did not distort API/DB saturation curves. Default `RATE_LIMIT_ENABLED=True` remained intact in `.env` and was verified independently in Phase C.1.
  - **Load Generator:** `grafana/k6:latest` (`k6 v2.4.0`) attached directly to `--network devflow_default`, sending traffic through `http://nginx` (`ws://nginx`).
  - **Isolated Benchmark Dataset (`scripts/k6/setup_bench.py`):** `50` seeded users × `20` words each (`1,000` words, `250` initial reviews), isolated from Phase B/C runs after volume reset.
- **Configurations Tested:**
  - **Baseline:** `1` Uvicorn worker, `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=10`, `DB_POOL_TIMEOUT=30`.
  - **Tuned (`tuned2w`, D.5):** `2` Uvicorn workers (`uvicorn --workers 2`), `DB_POOL_SIZE=10`, `DB_MAX_OVERFLOW=10` (worst-case DB connections = `2 × (10 + 10) + 1 worker + 1 adminer = 42 < 100`).

---

## 2. Phase D `k6` Benchmark Results

### Workload 1 — CPU-Bound Argon2 Auth (`scripts/k6/w1_auth_cpu.js`)

Mix: `20%` `POST /api/v1/auth/signup`, `80%` `POST /api/v1/auth/login`, `20ms` pacing sleep, `20s` per VU tier.

#### Baseline (`1` Uvicorn worker, pool `5 + 10`)

| VUs | RPS | Reqs | Fail % | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Peak App CPU | Peak PG CPU | Peak Pool Out | Firing / Pending Alerts |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 5 | 9.45 | 193 | 0.00% | 477.08 | 688.71 | 915.15 | 1,106.11 | 262.97% | 19.75% | 5.0 | `DbPoolExhausted:pending`, `DbPoolHighUtilization:pending` |
| 20 | 8.74 | 182 | 0.00% | 2,097.31 | 3,505.98 | 4,243.90 | 4,868.53 | 325.86% | 13.60% | 15.0 | `DbPoolExhausted:pending`, `DbPoolHighUtilization:pending` |
| 50 | 4.48 | 125 | 0.00% | 8,720.62 | 19,822.63 | 26,708.25 | 27,847.06 | 349.08% | 12.61% | 15.0 | +`SlowHttpRequestsP95:pending` |
| 100 | 10.24 | 289 | 0.00% | 6,712.39 | 20,435.43 | 27,224.47 | 28,114.90 | 284.44% | 11.17% | 15.0 | `DbPoolExhausted:pending`, `DbPoolHighUtilization:pending`, `SlowHttpRequestsP95:pending` |

Per-endpoint breakdown (Baseline): `5 VUs` (`login` p50/p95 `468.57 / 649.85 ms`; `signup` `537.80 / 801.51 ms`), `20 VUs` (`2,115.91 / 3,501.52 ms`; `2,016.51 / 3,392.20 ms`), `50 VUs` (`8,818.74 / 20,518.70 ms`; `8,565.62 / 13,467.46 ms`), `100 VUs` (`6,667.11 / 19,957.99 ms`; `6,840.17 / 25,946.16 ms`).

#### Tuned D.5 (`2` Uvicorn workers, pool `10 + 10`)

| VUs | RPS | Reqs | Fail % | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Peak App CPU | Peak PG CPU | Peak Pool Out |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 11.22 | 226 | 0.00% | 450.26 | 810.69 | 1,026.61 | 1,257.78 | 498.79% | 27.63% | 4.0 |
| 20 | 13.40 | 272 | 0.00% | 1,422.44 | 2,039.72 | 2,244.81 | 2,324.18 | 467.09% | 17.39% | 10.0 |
| 50 | 13.21 | 283 | 0.00% | 3,500.74 | 5,780.45 | 7,124.36 | 8,130.45 | 561.18% | 32.43% | 20.0 |
| 100 | 13.60 | 343 | 0.00% | 5,855.31 | 13,975.04 | 18,963.47 | 20,936.01 | 649.45% | 17.09% | 20.0 |

Container memory in `app` peaked at **313.8 MiB (`4.12%` of 7.446 GiB)** across 2 workers at 100 VUs.

#### Argon2 Offloaded (`offloaded`, `1` Uvicorn worker, bounded 4-thread pool + pre-hash `db.rollback()`, pool `5 + 10`)

| VUs | RPS | Reqs | Fail % | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Peak App CPU | Peak PG CPU | Peak Pool Out | Firing / Pending Alerts |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 5 | **16.55** | 334 | 0.00% | **276.76** | **374.65** | **439.71** | 501.44 | 665.63% | 15.31% | **0.0** | *None* |
| 20 | **17.52** | 359 | 0.00% | **1,087.36** | **1,494.41** | **1,675.47** | 1,743.99 | 730.50% | 29.80% | 14.0 | *None* |
| 50 | **17.11** | 369 | 0.00% | **2,635.08** | **4,792.89** | **6,577.81** | 9,863.10 | 832.48% | 31.67% | 15.0 | `DbPoolExhausted:pending`, `DbPoolHighUtilization:pending`, `SlowHttpRequestsP95:pending` |
| 100 | **16.81** | 392 | 0.00% | **5,177.91** | **10,648.09** | **13,853.25** | 15,692.94 | 834.04% | 26.28% | 15.0 | `DbPoolExhausted:pending`, `DbPoolHighUtilization:pending`, `SlowHttpRequestsP95:pending` |

Per-endpoint breakdown (`offloaded`): `5 VUs` (`login` p50/p95 `275.54 / 364.44 ms`; `signup` `296.31 / 390.12 ms`), `20 VUs` (`1,077.62 / 1,457.90 ms`; `1,114.61 / 1,585.88 ms`), `50 VUs` (`2,595.99 / 4,830.68 ms`; `2,689.04 / 4,448.83 ms`), `100 VUs` (`5,081.59 / 10,359.54 ms`; `5,257.27 / 10,869.81 ms`). Compared against single-worker Baseline, offloading raised throughput **+75%** at `5 VUs`, **2.00×** at `20 VUs`, **3.82×** at `50 VUs` (`4.48 → 17.11 RPS`), and **+64%** at `100 VUs`, while cutting `p95` by **46%–76%** (`100 VUs` `app` memory `133.2 MiB` / `1.75%`).

---

### Workload 2 — DB-Bound Vocabulary & Spaced-Repetition Mix (`scripts/k6/w2_vocab_db.js`)

Mix: `35%` `GET /api/v1/words`, `25%` `GET /api/v1/words?q=<term>` (`pg_trgm` GIN), `20%` `GET /api/v1/words/due`, `20%` `POST /api/v1/words/{id}/review`, `20ms` pacing sleep, `20s` per VU tier.

#### Baseline (`1` Uvicorn worker, pool `5 + 10`, pre-fix)

| VUs | RPS | Reqs | Fail % | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Peak App CPU | Peak PG CPU | Peak Pool Out |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 98.91 | 1,983 | 0.10%* | 25.74 | 58.61 | 85.75 | 158.15 | 164.96% | 17.10% | 3.0 |
| 20 | 109.24 | 2,213 | 0.00% | 150.97 | 273.15 | 342.46 | 545.01 | 97.75% | 32.45% | 14.0 |
| 50 | 107.79 | 2,187 | 0.00% | 397.30 | 1,112.62 | 1,636.80 | 2,243.04 | 170.36% | 26.37% | 14.0 |
| 100 | 102.89 | 2,144 | 0.05%* | 861.90 | 2,531.43 | 3,796.43 | 6,817.57 | 98.86% | 20.34% | 11.0 |

\* *All `3` failures in baseline W2 (`2` at 5 VUs, `1` at 100 VUs) were `500 OverflowError: date value out of range` in `app/service/word.py:125` caused by uncapped interval growth in `app/review/scheduler.py`. Fixed and re-verified at `0.00%` below.*

Baseline per-operation `p50 / p95` (ms) at `5 -> 20 -> 50 -> 100` VUs:
- `GET /words`: `23.86 / 51.14` → `137.88 / 241.62` → `409.46 / 1,125.22` → `879.70 / 2,590.93`
- `GET /words?q=<term>` (`pg_trgm`): `23.82 / 59.21` → `136.00 / 242.11` → `402.68 / 1,176.97` → `905.07 / 2,646.78`
- `GET /words/due`: `24.04 / 48.53` → `141.43 / 253.32` → `398.45 / 1,109.32` → `863.48 / 2,398.82`
- `POST /words/{id}/review`: `34.84 / 68.94` → `201.62 / 316.09` → `236.89 / 856.60` → `245.80 / 2,442.37`

#### Tuned D.5 (`2` Uvicorn workers, pool `10 + 10`, post-`MAX_INTERVAL_DAYS` fix)

| VUs | RPS | Reqs | Fail % | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Peak App CPU | Peak PG CPU | Peak Pool Out |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 98.16 | 1,967 | **0.00%** | 25.73 | 61.67 | 99.41 | 142.09 | 100.66% | 14.97% | 0.0* |
| 20 | **142.78** | 2,885 | **0.00%** | **98.83** | 268.20 | 381.55 | 578.12 | 265.44% | 43.59% | 5.0 |
| 50 | **111.94** | 2,276 | **0.00%** | 385.79 | **743.68** | 958.74 | 1,153.63 | 204.36% | 31.18% | 17.0 |
| 100 | 77.24 | 1,595 | **0.00%** | 1,005.50 | 3,152.86 | 5,106.14 | 9,252.45 | 368.87% | 68.30% | 19.0 |

\* *Prometheus scrapes a single Uvicorn worker `/metrics` per cycle unless `PROMETHEUS_MULTIPROC_DIR` is enabled (which also explains one transient `DevFlowTargetDown:pending` during worker swap at `5 VUs`).*

---

### Workload 3 — Mixed Learner Session + WebSocket Fanout (`scripts/k6/w3_mixed_ws.js`)

Profile (`1` Uvicorn worker, pool `5 + 10`): `30` concurrent `/ws/notifications` subscribers (`35s`, `32s` socket sessions + `ping`/`pong`) overlapped with `20` `api_learners` (`30s`, `10%` logins targeting active WS subscribers to drive RabbitMQ fanout, `50%` `GET /words`, `40%` `POST /words/{id}/review`).

| Scenario / Metric | Baseline (pre-fix) | Argon2 Offloaded (`offloaded`) | Delta |
|---|---:|---:|---:|
| `ws_connected_ok` (`101` + auth) | **100.00% (`60 / 60`)** | **100.00% (`60 / 60`)** | — |
| `ws_notifications_received` | 146 pushed events | **195 pushed events** (`0` WS errors) | **+33.6%** |
| Combined HTTP RPS / Total Reqs | 22.78 RPS (`1,473` reqs) | **31.42 RPS (`2,026` reqs)** | **+37.9%** |
| HTTP Failure Rate | `0.27%` (`4` pre-fix `500`s) | **0.00% (`0 / 2,026`)** | `-0.27%` |
| Overall HTTP `p50 / p95 / p99 / max` | `221.44 / 1,353.48 / 2,013.65 / 2,280.58 ms` | **`180.39 / 768.26 / 1,061.03 / 1,601.43 ms`** | **-43.2% `p95`** |
| `mixed_login` `p50 / p95 / p99` | `1,220.30 / 2,065.54 / 2,244.01 ms` | **`760.41 / 1,212.05 / 1,553.14 ms`** (`max 1,601.43`) | **-41.3% `p95`** |
| `mixed_review` `p50 / p95 / p99` | `241.27 / 616.65 / 748.48 ms` | **`220.10 / 372.00 / 460.11 ms`** (`max 610.94`) | **-39.7% `p95`** |
| Peak `app` CPU / Mem (`last`) | `294.28%` / `160.0 MiB` (`2.10%`) | **`374.64%` / `133.0 MiB` (`1.74%`)** | — |
| Peak `postgres` CPU / Peak Pool Out | `28.78%` / `15.0` | `47.57%` / `15.0` (`DbPoolExhausted:pending`, `DbPoolHighUtilization:pending`, `SlowHttpRequestsP95:pending`) | — |

---

## 3. Bottleneck Analysis & Recommendations

1. **Synchronous Argon2 Blocking Event Loop & Pinning DB Connections (`app/service/user.py`, `app/security/password.py` — Fixed):**
   - **Evidence:** Before offloading, `PasswordHash.recommended()` ran synchronously inside `async def signup` and `async def login` *after* `Depends(get_db)` and `get_user_by_email` checked out a PostgreSQL session. Even at `20 VUs` in W1, single-worker `app` CPU plateaued at **~9?10 RPS**, pushed `p95` to `20.4s` at `100 VUs`, and pinned `db_pool_checkedout = 15.0`. In W3, `10%` logins nearly doubled concurrent review `p95` (`316.09 ms` in W2 vs `616.65 ms` in W3).
   - **Fix Applied & Verified:** Added `hash_password_async` / `verify_password_async` backed by a bounded `ThreadPoolExecutor` (`max_workers=min(4, max(2, os.cpu_count() or 2))`) in `app/security/password.py`, and updated `app/service/user.py` (`signup`, `login`, `update_user`) to release the active DB transaction via `await db.rollback()` before offloading Argon2 and reload the ORM user afterward (`tests/auth/test_password_offload.py`). Live `offloaded` re-benchmarks improved single-worker W1 throughput up to **3.82×** (`4.48 → 17.11 RPS` at `50 VUs`), cut W1 `p95` by **46%–76%** (even outperforming the pre-fix 2-worker `tuned2w` run at `50` and `100 VUs`), raised W3 combined throughput by **+37.9%** (`22.78 → 31.42 RPS`), and dropped concurrent `mixed_review` `p95` by **39.7%** (`616.65 → 372.00 ms`).
2. **Single-Worker Python CPU Ceiling vs Multi-Worker Contention (`D.5`):**
   - **Evidence:** Under baseline W2 (`1` worker), throughput plateaued at **~109 RPS** at `20 VUs` while Postgres CPU remained modest (`17–32%`). Moving to `2` workers (`tuned2w`) boosted `20 VU` throughput by **+30.7%** (`109.24 → 142.78 RPS`) and lowered `50 VU` `p95` by **33.2%** (`1,112.62 → 743.68 ms`). At `100 VUs`, however, Postgres CPU surged to `68.30%`, `peak_db_pool_checkedout` hit `19.0`, and RPS regressed (`102.89 → 77.24 RPS`) due to DB lock/CPU contention.
   - **Recommendation:** Run `2` Uvicorn workers in high-throughput deployments **only** alongside `PROMETHEUS_MULTIPROC_DIR` (currently per-process metrics report only the scraped worker) and note that RabbitMQ `JOB_COMPLETED_EXCHANGE` fanout (`app/main.py:97`) already supports multi-worker WebSocket delivery without sticky sessions.
3. **Observability Gauge Accuracy (`app/database.py` & `prometheus/alert_rules.yml` — Fixed):**
   - **Evidence:** `sync_pool_metrics()` originally attached only to SQLAlchemy's `"checkout"` event (not `"checkin"`), so `db_pool_checkedout` stayed at its last checkout value until the next checkout. Additionally, because `db_pool_checkedout` includes `max_overflow` connections (`up to 15`), `db_pool_checkedout / db_pool_size >= 1` (`DbPoolExhausted`) alerted once base `pool_size=5` filled even while overflow connections remained healthy.
   - **Fix Applied:** Hooked SQLAlchemy's `"checkin"` event alongside `"checkout"` in `app/database.py` (accounting for SQLAlchemy dispatching `"checkin"` prior to `_return_conn()`), exported `db_pool_max_overflow` (`app/metrics.py`), and updated `DbPoolHighUtilization` / `DbPoolExhausted` in `prometheus/alert_rules.yml` to evaluate `db_pool_checkedout / (db_pool_size + db_pool_max_overflow)` (`tests/infra/test_metrics.py`, `tests/infra/test_observability_config.py`).
4. **Spaced-Repetition Date Overflow (`app/review/scheduler.py` — Fixed):**
   - **Evidence:** Unbounded `? 3` / `? 4` interval multiplication threw `OverflowError: date value out of range` (`500`) in `app/service/word.py:125` after ~11+ consecutive positive reviews on the same word (W2 `5/100 VUs` and W3).
   - **Fix Applied & Verified:** Added `MAX_INTERVAL_DAYS = 365_000` (~1,000 years) in `app/review/scheduler.py`, added regression tests in `tests/review/test_scheduler.py` (`32 passed`), and re-verified **`0.00%` failures** across all W2 `tuned2w` tiers.

---

## 4. Phase B & Phase C Verification Evidence

### Phase B — Automated Security & Contract Testing

| Check | Scope & Tooling | Result |
|---|---|---|
| OpenAPI Contract & Stateful Fuzzing | `Schemathesis 4.35.2` against development `/openapi.json` | Initially caught `7` unhandled `500`s from `2^63` integer overflow (`words.id` `INT4`, `OFFSET` `INT8`). Added `PG_INT32_MAX = 2_147_483_647` bounds + null-byte rejection (`tests/infra/test_input_bounds.py`). Re-run passed **1,034 / 1,034** (`/api/v1/*`) and **80 / 80** (`/api/v1/admin/users`) with **`0` 5xx** + verified cross-user `404` isolation. |
| Reverse-Proxy Headers & Baseline Scan | `OWASP ZAP` against `http://127.0.0.1` (`nginx`) | Initial scan `FAIL-NEW: 0 \| PASS: 61 \| WARN-NEW: 7`. Added `server_tokens off;`, `Permissions-Policy`, and `object-src 'none'; base-uri 'self'; form-action 'self'` to `nginx/nginx.conf` + `app/middleware/security_headers.py` (`tests/infra/test_security_headers.py`). Re-scan improved to **`FAIL-NEW: 0 \| PASS: 64 \| WARN-NEW: 4`** (4 remaining informational alerts triaged). |
| Route Isolation & Prod Secret Guardrails | Live probe + `find_secret_issues` | Confirmed `http://127.0.0.1/{metrics,docs,redoc,openapi.json}` return `404` at `nginx`; confirmed `ENVIRONMENT=production` rejects placeholder secrets and disables OpenAPI routes. |

### Phase C — Abuse, Concurrency & Chaos Drills

| Drill | Verified Behavior & Evidence |
|---|---|
| **C.1 Rate Limiting** | Exceeding `5/min` (`/api/v1/auth/*`) and `60/min` (`/api/v1/*`) returned `429 Too Many Requests` with `Retry-After` and `X-Request-ID`; `redis-cli ZRANGE rl:* 0 -1 WITHSCORES` matched sliding-window counts and expired cleanly after `60s`. |
| **C.2 Body Size Limits** | `Content-Length > 1 MiB` hit Nginx `client_max_body_size 1m` (`413`) at proxy edge; bypassing directly to `app:8000` with explicit `Content-Length > 1 MiB` and `Transfer-Encoding: chunked` (`18 × 64 KiB`) both returned JSON `413` (`{"detail":"request body too large"}`) + `X-Request-ID`. |
| **C.3 WebSocket Security** | Missing/invalid/delayed (`> 5.0s`) auth frames closed cleanly with `4001`; `ProxyHeadersMiddleware` mapped trusted proxy client IP on `"websocket"` scopes; exceeding `WS_MAX_CONNECTIONS_PER_USER=5` closed excess sockets with `4008`; exceeding `RATE_LIMIT_WS_REQUESTS=10/min` populated `rl:ws:<ip>` (`ZCARD=10`) and rejected upgrade pre-handshake with RFC 6455 HTTP `403`. |
| **C.4 Refresh Token Race** | Concurrent `POST /api/v1/auth/refresh` requests carrying the same refresh token yielded strictly `1` winner (`200`) and triggered `family_id` revocation, invalidating subsequent refreshes for that family (`401`). |
| **C.5 RabbitMQ Outage & Worker Recovery** | Stopping `rabbitmq` degraded signup gracefully (`200`, `job.status='pending'`); restarting `rabbitmq` reconnected `worker-1`, fired `reconcile_pending_jobs()` (~60s `_maintenance_loop` tick), marked the job `succeeded`, delivered email to Mailpit (`http://127.0.0.1:18025`), and pushed live WS notifications (`login_email`). Stale-lease (`300s`, `max_retries=3` → `failed`) and permanent/unknown-type failure paths verified directly. |
| **C.6 DB Backup & Restore** | Generated timestamped SQL dump (`18,075` bytes) from `devflow-postgres` and verified `_rotate_backups(..., retention_count=3)` rotation; restored via `psql -v ON_ERROR_STOP=1` into isolated `devflow_restore_test`, matching all `6` table row counts (`alembic_version`, `users`, `words`, `word_reviews`, `jobs`, `refresh_tokens`) and passing `/health/ready` (`200`) + `pg_trgm` reads (`GET /api/v1/words?q=resilience`). |

---

## 5. Reproducible Commands

```powershell
# 1. Start validation stack (Sentry disabled, Jaeger enabled) & seed isolated benchmark users/words
$env:VALIDATION_RATE_LIMIT_ENABLED = "false"
docker compose -f docker-compose.yml -f docker-compose.validation.yml --profile tracing up -d --wait
docker compose restart nginx
uv run python scripts/k6/setup_bench.py

# 2. Run stepped k6 workloads (5 -> 20 -> 50 -> 100 VUs, 20s per tier) + mixed WS
uv run python scripts/k6/run_bench.py --workload w1 --vus 5 20 50 100 --duration 20s --tag baseline
uv run python scripts/k6/run_bench.py --workload w2 --vus 5 20 50 100 --duration 20s --tag baseline
uv run python scripts/k6/run_bench.py --workload w3 --ws-vus 30 --api-vus 20 --duration-sec 35 --tag baseline

# 3. Restore default rate-limited Validation / Normal mode immediately after benchmarking
$env:VALIDATION_RATE_LIMIT_ENABLED = "true"
docker compose -f docker-compose.yml -f docker-compose.validation.yml --profile tracing up -d --wait
```
