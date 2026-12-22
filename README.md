# DevFlow

Full-stack FastAPI + React production engineering starter and reference app, built with **FastAPI**, **PostgreSQL 17**, **Redis**, **RabbitMQ**, **React + TypeScript**, **Nginx**, and a full **Prometheus / Loki / Grafana / Tempo / Pyroscope** observability stack.

It ships with an implemented example domain (**spaced-repetition vocabulary & reviews** — `Word` / `Review`) demonstrating ownership isolation, `pg_trgm` trigram search, atomic review scheduling, background jobs, real-time WebSocket notifications, and full test/load-test coverage.

## Architecture Overview

- **API (`app`, FastAPI + Uvicorn):** Versioned REST API under `/api/v1/*` (`/api/v1/auth`, `/api/v1/words`, `/api/v1/users`, `/api/v1/admin`), WebSocket notifications (`/ws/notifications`), health probes (`/health/live`, `/health/ready`), and bearer-protected Prometheus metrics (`/metrics`).
- **Identity & Auth:** JWT access + rotating refresh tokens with revocation, RBAC admin routes, 2-step email OTP signup, change-email OTP verification, optional phone SMS OTP verification (`mailpit` in dev / `melipayamak` in prod), Google OAuth/OIDC with a single-use exchange code (no JWTs in URLs), and forgot/reset password with full session revocation.
- **Worker (`worker`):** Async RabbitMQ consumer (`app.worker`) handling transactional email/OTP workflows (Mailpit/SMTP), SMS delivery, and job completion events pushed back over WebSockets.
- **Frontend (`frontend`, React 18 + TypeScript + Vite + Tailwind):** Type-safe API client backed by generated OpenAPI types (`frontend/src/types/openapi.d.ts`), silent token refresh, live WebSocket notification bell, runtime env injection, and optional `@sentry/react` error tracking.
- **Reverse Proxy (`nginx`):** Public entry point on port `80` routing `/api/*`, `/health/*`, and `/ws` to FastAPI while serving all SPA routes through the `frontend` container.
- **Data & Messaging:** PostgreSQL 17 (`pg_trgm` trigram search + Alembic migrations), Redis (sliding-window rate limiting + WebSocket connection limiting), and RabbitMQ (`rabbitmq_prometheus` metrics plugin).
- **Observability:** Prometheus + `postgres-exporter` + `redis-exporter`, **Loki + Promtail** structured JSON log aggregation (`docker_sd_configs`), **Grafana** provisioned dashboards & **Grafana Alerting** (wired locally to Mailpit), optional **Tempo** OpenTelemetry tracing (`tracing` profile), optional **Pyroscope** continuous profiling (`profiling` profile), and optional Sentry error tracking.

## Prerequisites

- **Python 3.14+** managed with [`uv`](https://docs.astral.sh/uv/)
- **Docker** & **Docker Compose v2**
- **Node.js 20+** (for local frontend checks, builds, and Playwright E2E)

### PyPI Mirror Note

`pyproject.toml` configures a regional PyPI mirror (`https://package-mirror.liara.ir/repository/pypi/simple`) as the default `uv` index. If the mirror is unavailable in your environment, override it cleanly:

```bash
uv sync --default-index https://pypi.org/simple
```

## Quick Start (Full Docker Stack)

1. **Create `.env` from the template and replace placeholder secrets:**

   ```bash
   cp .env.example .env
   ```

   Update at minimum:
   - `SECRET_KEY` (strong random JWT signing key)
   - `HEALTH_CHECK_SECRET` (header token for `X-Health-Token` on `/health/ready`)
   - `METRICS_SECRET` (bearer token used by Prometheus to scrape `/metrics`)
   - `GRAFANA_ADMIN_PASSWORD`

   Optional integrations:
   - **Email / OTP in local dev:** Leave `SMTP_HOST`, `SMTP_PORT`, `SMTP_USE_TLS`, and `SMTP_USE_SSL` commented out so `worker` delivers emails and OTPs straight to Docker **Mailpit**.
   - **Google OAuth:** Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` with authorized redirect URI `http://localhost/api/v1/auth/google/callback` (override via `GOOGLE_REDIRECT_URI`).
   - **SMS OTP:** Defaults to `SMS_PROVIDER=mailpit` (delivers SMS OTPs to Mailpit in dev). Switch to `melipayamak` with `MELIPAYAMAK_*` credentials for live SMS.

   > **Note:** In `ENVIRONMENT=production`, startup fails fast if placeholder or weak secrets are detected, and `/docs`, `/redoc`, and `/openapi.json` are automatically disabled.

2. **(Optional) Configure bootstrap admin seeding:**

   ```bash
   cp .env.seeder.example .env.seeder
   ```

   Set `SEEDER_ADMIN_EMAIL`, `SEEDER_ADMIN_USERNAME`, and `SEEDER_ADMIN_PASSWORD` in `.env.seeder`.

3. **Build and start all services:**

   ```bash
   docker compose up -d --build
   ```

   Optional observability profiles:

   ```bash
   # OpenTelemetry distributed tracing inside Grafana (set OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4318)
   docker compose --profile tracing up -d --build

   # Continuous CPU profiling inside Grafana (set PYROSCOPE_SERVER_ADDRESS=http://pyroscope:4040)
   docker compose -f docker-compose.yml -f docker-compose.profiling.yml --profile profiling up -d --build
   ```

4. **Run database migrations:**

   ```bash
   docker compose exec app /app/.venv/bin/alembic upgrade head
   ```

   > **Tip:** If you recreate only the `app` container while `nginx` keeps running, run `docker compose restart nginx` so Nginx refreshes the cached upstream IP.

5. **Seed an admin user (Windows PowerShell):**

   ```powershell
   .\seed_admin.ps1
   ```

## Compose Services & Ports

| Service | Default Host Port | Purpose |
| :--- | :--- | :--- |
| `nginx` | `127.0.0.1:80` | Public entry point (SPA + `/api/*`, `/health/*`, `/ws`) |
| `postgres` | `127.0.0.1:5432` | PostgreSQL 17 primary database |
| `adminer` | `127.0.0.1:8080` (`ADMINER_PORT`) | Web-based PostgreSQL GUI (`Server: postgres`) |
| `redis` | `127.0.0.1:6379` | Sliding-window rate limit & WebSocket counter store |
| `rabbitmq` | `127.0.0.1:5672` / `15672` | AMQP broker & management UI (`rabbitmq_prometheus` on internal `15692`) |
| `mailpit` | `127.0.0.1:1025` (`MAILPIT_SMTP_PORT`) / `8025` (`MAILPIT_UI_PORT`) | Local SMTP capture & web inbox |
| `prometheus` | `127.0.0.1:9090` | Metrics scraper & rule evaluator |
| `loki` | `127.0.0.1:3100` | Structured log aggregation |
| `grafana` | `127.0.0.1:3000` | Dashboards, Alerting, Logs (`Loki`), Traces (`Tempo`), & Profiles (`Pyroscope`) |
| `tempo` *(profile: `tracing`)* | `127.0.0.1:3200` (`TEMPO_PORT`, internal `4318`) | OpenTelemetry trace store & OTLP/HTTP collector |
| `pyroscope` *(profile: `profiling`)* | `127.0.0.1:4040` (`PYROSCOPE_PORT`) | Continuous CPU profiling server & flamegraph store |

Internal-only services without published host ports: `app` (`8000`), `frontend` (`80`), `worker`, `promtail`, `postgres-exporter` (`9187`), and `redis-exporter` (`9121`).

> **Note:** `.env.example` overrides `MAILPIT_UI_PORT=18025` to avoid common port conflicts. On Windows, if a host port (e.g. `1025` or `11025`) fails to bind with a socket permission error after reboot, Windows Hyper-V/WinNAT has reserved that port range—pick a different free port in `.env` via `MAILPIT_SMTP_PORT` / `MAILPIT_UI_PORT` / `ADMINER_PORT`.

## Local Development (Without Full Stack Containers)

1. **Install dependencies:**

   ```bash
   uv sync --locked
   cd frontend && npm ci
   ```

2. **Start PostgreSQL (and Redis/RabbitMQ/Mailpit as needed):**

   ```bash
   docker compose up -d postgres redis rabbitmq mailpit
   ```

3. **Apply migrations:**

   ```bash
   uv run alembic upgrade head
   ```

4. **Run the API, worker, and frontend dev server:**

   ```bash
   uv run uvicorn app.main:app --reload
   uv run python -m app.worker
   cd frontend && npm run dev
   ```

## Testing, Linting & Type Checking

Run the same checks enforced by GitHub Actions CI:

### Backend

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy app
docker compose up -d postgres
uv run pytest -q --cov=app --cov-report=term-missing --cov-fail-under=75
uv run pip-audit
```

### Frontend

```bash
cd frontend
npm run lint
npm run format:check
npm run typecheck
npm run test
npm run build
```

Regenerate frontend TypeScript types whenever backend OpenAPI schemas change:

```bash
uv run python scripts/export_openapi.py --output frontend/openapi.json
cd frontend && npm run gen:types
rm -f frontend/openapi.json
```

### End-to-End & Invariant Verification

With the Docker stack running:

```bash
# Playwright E2E (set E2E_MAILPIT_URL if MAILPIT_UI_PORT differs from 8025)
cd frontend && npm run test:e2e

# System invariants (Nginx routing, auth/refresh race, rate limiting, etc.)
uv run python scripts/verify_invariants.py
```

## Using DevFlow as a Starter Template

Everything outside the example `Word` / `Review` domain is reusable infrastructure (auth, OTP, OAuth, RBAC, rate limiting, worker/RabbitMQ, WebSockets, Nginx, observability, CI, and Playwright harness).

To adapt DevFlow for a new domain, keep the `Word` / `Review` slice as a blueprint while building your own feature, then remove or replace:

- **Backend models & migrations:** `app/models/word.py`, `app/models/review_word.py` (plus a new Alembic migration dropping those tables)
- **Backend layers:** `app/crud/word.py`, `app/service/word.py`, `app/schemas/word.py`, `app/schemas/review.py`, `app/routes/word.py`, and `app/review/scheduler.py`
- **Backend tests:** `tests/word/`, `tests/review/` (and word/review references in `app/main.py` & `scripts/verify_invariants.py`)
- **Frontend:** `frontend/src/pages/WordsPage.tsx`, `frontend/src/pages/EditWordPage.tsx`, `frontend/src/pages/ReviewPage.tsx` (plus their `.test.tsx` files, routes in `frontend/src/App.tsx`, and nav links in `frontend/src/components/Navbar.tsx`)
- **Load testing:** `scripts/k6/` scenarios targeting `/api/v1/words`

## Database Backups

PostgreSQL logical backups are handled by `scripts/backup_db.py` when `BACKUP_ENABLED=True`:

```bash
uv run python scripts/backup_db.py
```

## Additional Documentation

- `docs/ADR-token-storage.md` — Token storage and threat-model decision (`localStorage` vs `httpOnly` cookies)
- `docs/OBSERVABILITY_ALERTS.md` — Alert rules, thresholds, Loki/Tempo/Pyroscope querying, exporters, and Grafana Alerting triage
- `docs/INFRA_LEARNING_PLAN.md` — Hands-on infrastructure & observability learning track
- `docs/LOAD_TESTING.md` — Load-testing methodology, k6 scenarios, and benchmark notes
- `docs/ENGINEERING_DISCOVERY.md` — Architecture & systems engineering discovery notes
- `docs/VALIDATION_ROADMAP.md` — Security, load-testing, chaos drills, and systems validation roadmap
- `docs/ROADMAP.md` — Completed engineering phases and historical design record
