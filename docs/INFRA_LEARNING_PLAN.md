# DevFlow Infrastructure & Operations Learning Plan

> Living plan for **Option 2** (strengthening infrastructure, observability, data, and deployment skills on DevFlow before extracting a template or launching a commercial project). Nothing here starts implementation automatically - each item is done one small step at a time on explicit go-ahead.

---

## 1. Overall Sequence (Big Picture)

1. **Now - Infrastructure & Operations Mastery on DevFlow (Option 2):**
   Learn and practice observability, containers/Nginx, Postgres/Redis/RabbitMQ internals, CI/CD, and one real VPS deployment directly on this live stack.
2. **Next - Reusable Starter Foundation (Option 1):**
   Once every service and config file is genuinely understood, tag DevFlow as a clean reference foundation (or extract a stripped auth + DB + jobs + React + CI starter repo without English-learning domain code).
3. **Then - Commercial Product (Option 4):**
   Start a separate money-making project from **problem -> willingness to pay -> distribution -> lean MVP** (keeping infra minimal on day 1 and pulling in DevFlow patterns only as real usage justifies them).
   - *DevFlow product Phases 9-13 in `docs/ROADMAP.md` stay paused unless explicitly revisited.*

---

## 2. Observability Upgrades Queue (Module 1, One Step at a Time)

All four signals unified inside **Grafana** (`http://127.0.0.1:3000`):

- [ ] **Step 1 - Grafana Alerting instead of Alertmanager:**
  Remove the unused `alertmanager` container/config, wire Grafana's built-in Alerting SMTP to local **Mailpit** (`mailpit:1025`), and trigger a test alert to verify email delivery. *(Keep Prometheus `alert_rules.yml` evaluation working for `scripts/k6/run_bench.py` or update the benchmark script cleanly.)*
- [ ] **Step 2 - RabbitMQ Metrics in Prometheus & Grafana:**
  Enable RabbitMQ's built-in `rabbitmq_prometheus` plugin (`rabbitmq:15692`), add a scrape job to `prometheus.yml`, and build queue-backlog / consumer panels in Grafana.
- [ ] **Step 3 - Swap Jaeger -> Tempo (Traces inside Grafana):**
  Replace `jaeger` with `grafana/tempo` backed by a persistent volume, wire it as a Grafana datasource (`trace_id` link from Loki logs -> Tempo waterfall), and update `scripts/control_panel.py`.
- [ ] **Step 4 - Add Pyroscope (Continuous Profiling Lab):**
  Add `grafana/pyroscope` + `pyroscope-io` Python instrumentation as an educational lab, run `k6` load, and inspect CPU flamegraphs inside Grafana.
- [ ] **Step 5 - Fix Existing DB Pool Gauge Bug (`docs/LOAD_TESTING.md` #3):**
  Hook SQLAlchemy's `"checkin"` event alongside `"checkout"` in `app/database.py` so `db_pool_checkedout` drops back to `0` when idle, and update `DbPoolExhausted` alert math to reflect `pool_size + max_overflow`.

---

## 3. Core Infrastructure Modules (Modules 2-5)

- **Module 2 - Docker Compose & Nginx Reverse Proxy:**
  - Container DNS (`app:8000`, `prometheus:9090`) vs host ports (`127.0.0.1:*`), multi-stage `Dockerfile`, persistent volumes vs ephemeral state, healthchecks.
  - `nginx/nginx.conf`: SPA vs `/api/*` vs `/ws/*` routing, `413` body limits, security headers, blocked internal routes (`/metrics`, `/docs`), `ProxyHeadersMiddleware` / `X-Forwarded-For`.
- **Module 3 - PostgreSQL, Redis & RabbitMQ Mechanics:**
  - **PostgreSQL:** `EXPLAIN ANALYZE` on `pg_trgm` GIN search vs `ILIKE`, SQLAlchemy `QueuePool` sizing, row locks (`FOR UPDATE`), live `pg_dump` + restore exercise.
  - **Redis:** Inspecting sliding-window `rl:*` sorted sets and TTLs via `redis-cli`.
  - **RabbitMQ:** Exchanges, queues, consumer ACKs, and live chaos (`Chaos: Stop RabbitMQ` -> graceful degradation -> recovery & worker reconciliation).
- **Module 4 - CI/CD & Production Security Guardrails:**
  - Walking `.github/workflows/ci.yml` gates (Ruff, Mypy, real-Postgres Pytest, OpenAPI schema drift, Gitleaks/audit, Playwright E2E, live Phase C invariants).
  - Understanding why `429`, `413`, WS `4001`/`4008`, refresh-token family revocation, CSP, and `ENVIRONMENT=production` secret guards exist.
- **Module 5 - Real Deployment Capstone (Phase 14 Lite):**
  - Deploying once to a real Linux VPS: SSH, firewall, Docker Compose in production mode, domain + HTTPS/TLS, off-repo secrets, and testing backup + restore on a live server.
