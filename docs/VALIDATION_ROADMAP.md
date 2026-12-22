# DevFlow Validation Roadmap: Security, Load Testing & Systems Mastery

> **Status:** Operational validation record (Phases A–E completed; Phase 13 is complete and product phases 9–12 continue in the sibling `WordFlow` repository).

## Purpose & Principles

DevFlow already has strong unit/API tests (`pytest`), lint/type checks (`ruff`, `mypy`), CI security audits (`pip-audit`, `npm audit`), and containerized observability. However, unit tests and static CI checks do not prove how the **live full stack** behaves under fuzzing, concurrent token races, broker outages, reverse-proxy header edge cases, or CPU/database saturation.

This roadmap organizes live-system verification into five sequential phases (**A → E**):

- **Distinguish states clearly:** *implemented*, *unit-tested*, and *live-verified under stress or fault injection* are separate milestones.
- **No fabricated numbers:** Never record estimated or extrapolated performance metrics. Every latency, throughput, and error rate in Phase E (`docs/LOAD_TESTING.md`) must come directly from measured local runs.
- **Reproducible artifacts:** Keep scripts, findings, and exact commands repeatable so improvements can be measured before/after changes.

---

## Workstation Hardware & Guardrails

Designed for the target local environment (**Ryzen 5 CPU, 16 GB DDR4 host RAM, Docker Desktop / WSL2 observed limit 7.446 GiB**):

- [x] **Disable external Sentry reporting during stress/chaos runs:** Ensure `SENTRY_DSN=` (and `VITE_SENTRY_DSN=`) are blank in `.env` during fuzzing, abuse drills, and load tests so intentional `429`, `413`, `5xx`, or container-restart tests do not exhaust Sentry quota.
- [x] **Monitor container memory continuously:** Check `docker stats --no-stream` before each phase and during load ramps. Abort or pause load if host RAM approaches saturation or heavy swap thrashing starts.
- [x] **Manage WSL2 memory budget:** Close heavy desktop browsers if needed during Phase D throughput runs, or keep load within the observed 7.45 GiB WSL2 cap.
- [x] **Keep state clean between stages:** Use `docker compose down -v` when resetting databases/Loki volumes between distinct test tracks (preserve `./backups` separately before volume resets).
- [x] **Ramp load gradually:** Always step `k6` Virtual Users conservatively (`5 -> 20 -> 50 -> 100`) instead of starting at high concurrency.
- [x] **Document any topology compromises:** If non-critical UI containers (`adminer`, `mailpit`) are temporarily paused during Phase D to stay within the WSL2 RAM ceiling, record that exact topology in `docs/LOAD_TESTING.md`.

---

## Phase A: Live Observability & Baseline Sanity Check

**Goal:** Prove that all Compose services, metrics, structured logs, traces, and Redis Lua scripts operate end-to-end before injecting faults or traffic.

### A.1 Full Stack & Tracing Bring-Up

- [x] Start the full stack including the Jaeger tracing profile (`docker compose --profile tracing up -d --build`).
- [x] Run Alembic migrations (`alembic upgrade head` in `app` startup CMD / `docker compose exec`) and bootstrap admin seeding.
- [x] Capture baseline idle memory usage across all containers with `docker stats --no-stream` and verify total usage fits comfortably within the WSL2 RAM limit.

### A.2 Prometheus Metrics & Alert Rules

- [x] Verify Prometheus targets (`http://127.0.0.1:9090/targets`) show `up{job="devflow"} == 1` using the configured `METRICS_SECRET` bearer token.
- [x] Confirm alert rules from `prometheus/alert_rules.yml` are loaded (`DevFlowTargetDown`, `HighHttp5xxRate`, `SlowHttpRequestsP95`, `DbPoolHighUtilization`, `DbPoolExhausted`).
- [x] Verify live `db_pool_size` and `db_pool_checkedout` gauges update dynamically on `/metrics` (via `sync_pool_metrics()` and SQLAlchemy `"checkout"` events) alongside `http_requests_total` and `http_request_duration_seconds`.
- [x] Open Grafana (`http://127.0.0.1:3000`) and visually confirm both provisioned `Prometheus` and `Loki` datasources plus the DevFlow dashboard render live data.

### A.3 End-to-End Request Correlation

- [x] Send HTTP requests through `nginx` (`http://127.0.0.1`) and confirm `X-Request-ID` is present on normal responses and outer middleware rejections.
- [x] Query Loki by `request_id` (`{compose_service="app"} |= "<X-Request-ID>"`) and confirm structured JSON logs from `app` match the returned `X-Request-ID`.
- [x] Verify Jaeger (`http://127.0.0.1:16686`) receives distributed OpenTelemetry traces for `devflow-api` and `devflow-worker` including SQLAlchemy spans.

### A.4 Live Redis Rate-Limiter Inspection

- [x] Inspect Redis (`docker compose exec redis redis-cli KEYS "rl:*"`) while sending auth and API requests to confirm `_SLIDING_WINDOW_LUA` creates sorted sets `rl:auth:<ip>` and `rl:api:<ip>`.

### Phase A Baseline & Findings

- **Observed Idle Memory (15 containers including Jaeger):** **~657 MiB / 7.45 GiB** (`devflow-rabbitmq` 167.3 MiB, `devflow-app-1` 121.9 MiB, `devflow-worker-1` 96.4 MiB, `devflow-grafana` 58.6 MiB, `devflow-loki` 52.1 MiB, `devflow-promtail` 36.0 MiB, `devflow-postgres` 30.8 MiB, `devflow-mailpit` 23.8 MiB, `devflow-prometheus` 20.0 MiB, others <15 MiB each).
- **Docker Build Fix:** `deb.debian.org` timed out locally during `apt-get`; added optional `DEBIAN_MIRROR` build arg to `Dockerfile`, `docker-compose.yml`, and `.env.example` (verified with `http://mirror.arvancloud.ir`, leaving GitHub Actions CI unchanged).
- **Tracing Endpoint Bug Caught & Fixed:** `app/tracing.py` passed bare `OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318` verbatim to `OTLPSpanExporter(endpoint=...)`, dropping `/v1/traces` (missed by unit tests using `InMemorySpanExporter`). Added `_normalize_otlp_traces_endpoint` + test in `tests/infra/test_tracing.py`.
- **Nginx Upstream Caching Note:** Recreating `app` without restarting `nginx` yields temporary `502` because Nginx resolves `server app:8000` once at startup (`docker compose restart nginx` resolves it; dynamic Docker DNS `resolver 127.0.0.11` is a candidate follow-up improvement).

**Exit Criteria:** Every container is healthy, idle RAM footprint is recorded, and a single user request can be traced across HTTP response headers, Prometheus metrics, Loki JSON logs, Jaeger spans, and Redis ZSET keys.

---

## Phase B: API Fuzzing & Security Audit

**Goal:** Catch schema edge cases, unhandled `500` errors, response-header gaps, and route-exposure leaks using automated black-box security tooling.

### B.1 OpenAPI Contract & Stateful Fuzzing (`Schemathesis`)

- [x] Run Schemathesis against DevFlow's development OpenAPI schema (`/openapi.json` on `app` when `ENVIRONMENT=development`) covering `/api/v1/auth`, `/api/v1/users`, `/api/v1/words`, and `/api/v1/admin`.
- [x] Verify **0 unhandled `500 Internal Server Error`** responses across malformed JSON, boundary integers, oversized strings, and invalid types (`422` validation or structured `4xx` only).
- [x] Verify stateful CRUD flows and cross-user isolation on `/api/v1/words/{word_id}` and `/api/v1/words/{word_id}/reviews` (one user cannot read, update, review, or delete another user's words).
- [x] Fix any discovered schema, validation, or serialization defects with regression tests in `tests/`.

### B.2 Reverse-Proxy Headers & Baseline Scan (`OWASP ZAP`)

- [x] Run OWASP ZAP baseline scan against the public `nginx` entrypoint (`http://127.0.0.1`).
- [x] Verify security response headers set/normalized in `nginx/nginx.conf`:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
  - `Content-Security-Policy` (`default-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`, `ws:`/`wss:` `connect-src`)
- [x] Confirm Nginx isolation blocks `/metrics`, `/docs`, `/redoc`, and `/openapi.json` with `404` before SPA fallback even when `ENVIRONMENT=development`.
- [x] Verify CORS behavior against allowed vs disallowed `Origin` headers.

### B.3 Production Secret & Docs Guardrails Check

- [x] Verify `ENVIRONMENT=production` startup validation (`find_secret_issues`) rejects weak/placeholder `SECRET_KEY`, `HEALTH_CHECK_SECRET`, or `METRICS_SECRET` and disables `/docs`, `/redoc`, and `/openapi.json` at FastAPI level as well.

### Phase B Findings & Remediation

- **Integer Overflow `500`s Caught & Fixed (`Schemathesis 4.35.2`):** Initial fuzzing caught 7 `500` errors caused by `9223372036854775808` (`2^63`) overflowing PostgreSQL `INT4` (`words.id`) and `INT8` (`OFFSET`) in `asyncpg`. Added `PG_INT32_MAX = 2_147_483_647` (`Path(ge=1, le=PG_INT32_MAX)` / `Query(ge=0, le=PG_INT32_MAX)`) across `app/routes/word.py` and `app/routes/admin.py`, rejected `\x00` null bytes on text inputs in `app/schemas/word.py`, `app/schemas/user.py`, and `q`, and added regression tests in `tests/infra/test_input_bounds.py`. Re-runs passed **1,034/1,034** (`/api/v1/*` excluding `/users/me`) and **80/80** (`/api/v1/admin/users` with admin token), plus live `/users/me` and cross-user `404` isolation checks.
- **Nginx & Security Header Hardening (`OWASP ZAP`):** Initial scan (`FAIL-NEW: 0 | PASS: 61 | WARN-NEW: 7`) flagged version disclosure in `Server` (`10036`/`20020`), missing `Permissions-Policy` (`10063`), and missing non-fallback CSP directives (`10055`). Added `server_tokens off;`, `Permissions-Policy`, and `object-src 'none'; base-uri 'self'; form-action 'self'` to `nginx/nginx.conf` and `app/middleware/security_headers.py` (+ `tests/infra/test_security_headers.py`). Re-scan improved to **`FAIL-NEW: 0 | PASS: 64 | WARN-NEW: 4`** (remaining 4 are benign/informational: non-storable SPA root cache semantics `[10049]`, intentional `https://*.ingest.sentry.io` wildcard CSP `[10055]`, modern web app `[10109]`, and omitted COEP `[90004]`).

**Exit Criteria:** Schemathesis finishes with zero unexpected `5xx` errors, OWASP ZAP findings are triaged (high/medium resolved or explicitly documented with rationale), and Nginx route isolation is confirmed live.

---

## Phase C: Abuse, Concurrency & Chaos Drills

**Goal:** Prove that defensive middleware, token-family revocation, RabbitMQ worker recovery, and PostgreSQL backup/restore work under deliberate abuse and infrastructure failures.

### C.1 Rate-Limit Abuse Verification

- [x] Exceed `RATE_LIMIT_AUTH_REQUESTS` (`5` requests / `60s`) on `/api/v1/auth/*` and `RATE_LIMIT_API_REQUESTS` (`60` requests / `60s`) on `/api/v1/*`.
- [x] Confirm `429 Too Many Requests` responses include a valid `Retry-After` header and `X-Request-ID` (outermost `RequestIdMiddleware`).
- [x] Confirm Redis ZSET counts (`ZRANGE rl:auth:<ip> 0 -1 WITHSCORES`) match enforced windows and expire cleanly after the window passes.

### C.2 Payload Size Limits (Content-Length & Chunked)

- [x] Send an oversized request (> `MAX_REQUEST_BODY_SIZE=1048576` bytes) with explicit `Content-Length` and verify immediate `413` rejection with `X-Request-ID`.
- [x] Send a `Transfer-Encoding: chunked` request exceeding 1 MiB without `Content-Length` and verify `LimitBodySizeMiddleware` streams/buffers safely up to the limit and rejects with `413` + `X-Request-ID`.

### C.3 WebSocket Auth, Proxy IP & Connection Limits

- [x] Connect to `/ws/notifications` behind `nginx` and verify:
  - Missing, invalid, or delayed (> `WS_AUTH_TIMEOUT=5.0s`) first auth frame (`{"type": "auth", "token": "..."}`) closes cleanly with code `4001`.
  - Trusted-proxy `X-Forwarded-For` / `X-Real-IP` resolution via `ProxyHeadersMiddleware` maps client IPs properly on `"websocket"` scopes.
  - Opening > `WS_MAX_CONNECTIONS_PER_USER` (`5`) concurrent authenticated sockets closes excess connections with code `4008`.
  - Exceeding `RATE_LIMIT_WS_REQUESTS` (`10` connects / `60s`) triggers connect-time close code `4008` via `rl:ws:<client_ip>` (live Uvicorn/Nginx rejects pre-handshake with HTTP `403`; see Phase C Findings).

### C.4 Concurrent Refresh Token Race & Family Revocation

- [x] Issue simultaneous `POST /api/v1/auth/refresh` requests carrying the same valid refresh token.
- [x] Verify strictly one rotation succeeds while concurrent/subsequent replay triggers token-family (`family_id`) revocation, invalidating follow-up refreshes for that token family.

### C.5 RabbitMQ Outage & Worker Recovery Drills

- [x] Trigger signup/login actions creating DB `Job` records while stopping `rabbitmq` (`docker compose stop rabbitmq`) and confirm graceful degradation without API crashes.
- [x] Restart `rabbitmq` (`docker compose start rabbitmq`) and verify `worker_loop()` reconnects and `reconcile_pending_jobs` (after the 60s orphan threshold) republishes pending jobs, delivering emails to Mailpit (`http://127.0.0.1:18025`) and pushing `job_completed` notifications over `/ws/notifications`.
- [x] Verify stale-running recovery logic (`recover_stale_jobs` 300s lease) and retry/failure boundaries (`max_retries`, permanent errors) behave as designed.

### C.6 Database Backup & Restore Drill

- [x] Run `scripts/backup_db.py` with `BACKUP_ENABLED=True` and confirm timestamped `backup_*.sql` creation and `BACKUP_RETENTION_COUNT` rotation.
- [x] Spin up a clean Postgres container/database, restore from the generated `.sql` file, and verify schema tables, users, words, and review counts match pre-backup state and pass `/health/ready` + API reads.

### Phase C Findings & Observations

- **Nginx `1m` Edge vs FastAPI `LimitBodySizeMiddleware` (C.2):** Nginx's default `client_max_body_size 1m` (`1,048,576` bytes) rejects oversized payloads at the proxy edge with Nginx `413` (no `X-Request-ID`), while `LimitBodySizeMiddleware` provides defense-in-depth on `app:8000`, rejecting both explicit `Content-Length > 1 MiB` and `Transfer-Encoding: chunked` streams (`18 x 64 KiB`) with JSON `413` (`{"detail":"request body too large"}`) + `X-Request-ID`.
- **Live RFC 6455 Pre-Handshake Rejection vs Starlette `TestClient` (C.3):** When `RATE_LIMIT_WS_REQUESTS` (`10/min`) is exceeded before `websocket.accept()`, `app/routes/notification.py` calls `await websocket.close(code=4008)`. Starlette `TestClient` surfaces `4008`, whereas live Uvicorn + Nginx enforces RFC 6455 (a `CLOSE` frame cannot precede `101 Switching Protocols`) and rejects the upgrade handshake with HTTP `403` (`rl:ws:<ip>` verified at `ZCARD=10`; `frontend/src/lib/ws.ts` only branches specifically on `4001`, so HTTP `403` pre-handshake is safe).
- **RabbitMQ Outage Reconnect & Reconcile Timing (C.5):** `aio_pika.connect_robust` catches broker disconnects inside `queue.iterator()` and reconnects silently in 5s intervals without unwinding `RabbitMQ.consume()`. Consequently, orphaned `pending` jobs created during an outage wait for the 60s `_maintenance_loop` tick (`reconcile_pending_jobs(older_than_seconds=60)`) after broker recovery before re-publish + SMTP delivery + `job_completed` fanout WS push complete.
- **Host vs Container `pg_dump` on Windows (C.6):** Windows host lacked native `pg_dump` on `PATH`, so live backup used `devflow-postgres` container `pg_dump` (`18,075` bytes) while `_rotate_backups(..., retention_count=3)` was verified via `scripts/backup_db.py`. Restoring into `devflow_restore_test` matched all 6 table row counts (`alembic_version`, `users`, `words`, `word_reviews`, `jobs`, `refresh_tokens`) and passed `/health/ready` (`200`) plus `pg_trgm` trigram search (`GET /api/v1/words?q=resilience`).

**Exit Criteria:** Every abuse, race-condition, broker-restart, and backup/restore scenario produces observed, logged evidence matching expected invariants.

---

## Phase D: Controlled Load & Saturation Benchmarking (`k6`)

**Goal:** Measure real latency percentiles, throughput limits, and bottleneck transitions (`CPU` vs `DB pool` vs `worker queue`) using reproducible `k6` scripts within local hardware limits.

### D.1 Benchmark Preparation & Hygiene

- [x] Keep `SENTRY_DSN=` disabled in `.env`.
- [x] Keep a clean, isolated benchmark test dataset (seeded words & test users) separate from security sign-off runs.
- [x] If benchmarking pure API/DB saturation without triggering `429` middleware blocks, document any temporary `RATE_LIMIT_ENABLED=False` or raised limit override used strictly during the throughput run?and restore default settings immediately afterward.
- [x] Watch Grafana (`http_request_duration_seconds`, `db_pool_checkedout`, `db_pool_size`) and `docker stats --no-stream` throughout every step.

### D.2 Workload 1 — CPU-Bound Auth Saturation

- [x] Benchmark `POST /api/v1/auth/signup` and `POST /api/v1/auth/login` (Argon2 password hashing) stepping VUs `5 -> 20 -> 50 -> 100`.
- [x] Record RPS plateau, `p50`/`p95`/`p99` response times, error rates, and `app` container CPU%/RAM%.

### D.3 Workload 2 — DB-Bound Vocabulary & Spaced-Repetition Mix

- [x] Benchmark authenticated learner operations: `GET /api/v1/words`, `GET /api/v1/words?q=<term>` (`pg_trgm` trigram search), `GET /api/v1/words/due`, and `POST /api/v1/words/{word_id}/review` across `5 -> 20 -> 50 -> 100` VUs.
- [x] Observe `db_pool_checkedout` relative to `DB_POOL_SIZE=5` + `DB_MAX_OVERFLOW=10` and verify whether `DbPoolHighUtilization` (>80%) or `DbPoolExhausted` alerts fire under heavy DB contention.

### D.4 Workload 3 — Mixed Learner Session + WebSocket Fanout

- [x] Combine periodic login/word-review traffic with concurrent idle/active `/ws/notifications` subscribers to verify `ConnectionManager` stability, memory growth, and event delivery latency.

### D.5 Controlled Configuration Comparison (Optional)

- [x] Compare baseline (`1` Uvicorn worker, `DB_POOL_SIZE=5`) against a tuned variant (e.g., `2` Uvicorn workers and/or `DB_POOL_SIZE=10`) under the exact same workload while staying inside the WSL2 memory ceiling.
- [x] Verify total PostgreSQL `max_connections` headroom (`workers * (db_pool_size + db_max_overflow) + worker + admin`) before adopting any pool/worker change.

### Phase D Findings & Summary

- **Synchronous Argon2 CPU Bottleneck (W1 & W3):** `PasswordHash.recommended()` executes synchronously inside `async def signup`/`login` while a DB session is already checked out, saturating single-worker `app` at **~9?10 RPS** (`263?349%` CPU, `p95` `20.44 s` at `100 VUs`) and pinning `db_pool_checkedout = 15.0` (`DbPoolExhausted:pending`). Even `10%` logins in W3 (`WS=30, API=20`) doubled concurrent `review` `p95` (`316.09 ms` -> `616.65 ms`) while WebSocket handshakes stayed `100%` (`60/60`, `146` notifications delivered).
- **Single-Worker Ceiling & Multi-Worker Trade-Off (W2 & D.5):** Baseline W2 saturated at **~109 RPS** at `20 VUs`. Switching to `2` Uvicorn workers + `DB_POOL_SIZE=10` (`42 < 100` Postgres `max_connections`) increased `20 VU` throughput by **+30.7%** (`142.78 RPS`) and cut `50 VU` `p95` by **33.2%** (`743.68 ms`), before Postgres CPU hit `68.30%` at `100 VUs`.
- **Spaced-Repetition Overflow Bug Fixed:** Repeated `good`/`easy` reviews in W2/W3 triggered `OverflowError: date value out of range` (`500`) in `app/service/word.py:125`. Added `MAX_INTERVAL_DAYS = 365_000` in `app/review/scheduler.py` + regression tests in `tests/review/test_scheduler.py` (`32 passed`), eliminating all `500`s (`0.00%` failure across W2 `tuned2w`).

**Exit Criteria:** Reproducible `k6` scripts exist for Workloads 1?3, with measured `p50`/`p95`/`p99`, RPS, error rates, and container resource profiles captured at each VU step without crashing the host/Docker stack.

---

## Phase E: Defendable Benchmark & Validation Report

**Goal:** Consolidate all verified measurements, bottleneck findings, security scan results, and recovery drills into a single engineering reference document.

### E.1 Author `docs/LOAD_TESTING.md`

- [x] Document the exact hardware and Compose topology used (Ryzen 5 CPU, host RAM, WSL2 RAM limit, service list, Uvicorn worker count, DB pool settings).
- [x] Publish measured `k6` results tables (`p50`, `p95`, `p99`, RPS, `http_req_failed` %) for Workloads 1?3 and any configuration comparison runs.
- [x] Document the primary bottlenecks discovered (e.g., Argon2 CPU ceiling vs Postgres connection pool vs event-loop contention) and concrete recommendations backed by observed metrics.
- [x] Summarize Phase B (Schemathesis, OWASP ZAP) and Phase C (rate limits, chunked 413, WS proxy/limits, refresh token race, RabbitMQ reconnect/reconcile, `pg_dump` restore) verification evidence with exact reproducible commands.

**Exit Criteria:** `docs/LOAD_TESTING.md` contains zero unverified claims, every finding ties back to recorded tool output or Prometheus/Loki evidence, and default `.env`/security settings are restored cleanly.
