# DevFlow

Spaced-repetition vocabulary and async background job platform built with **FastAPI**, **PostgreSQL 17**, **Redis**, **RabbitMQ**, **React**, **Nginx**, and a full **Prometheus / Alertmanager / Loki / Grafana** observability stack.

## Architecture Overview

- **API (`app`, FastAPI + Uvicorn):** Versioned REST API under `/api/v1/*` (`/api/v1/auth`, `/api/v1/words`, `/api/v1/users`, `/api/v1/admin`), WebSocket notifications (`/ws/notifications`), health probes (`/health/live`, `/health/ready`), and bearer-protected Prometheus metrics (`/metrics`).
- **Worker (`worker`):** Async RabbitMQ consumer (`app.worker`) handling transactional emails (welcome & reminder workflows via Mailpit/SMTP) and job completion events pushed back over WebSockets.
- **Reverse Proxy (`nginx`):** Public entry point on port `80` routing `/api/*`, `/health/*`, and `/ws` to FastAPI while serving all SPA routes through the `frontend` container.
- **Data & Messaging:** PostgreSQL 17 (`pg_trgm` trigram search + Alembic migrations), Redis (sliding-window rate limiting + WebSocket connection limiting), and RabbitMQ.
- **Observability:** Prometheus + Alertmanager (`prometheus/alert_rules.yml`), Loki + Promtail structured JSON log aggregation (`docker_sd_configs`), Grafana dashboards, optional Jaeger OpenTelemetry tracing (`tracing` Compose profile), and optional Sentry error tracking.

## Prerequisites

- **Python 3.14+** managed with [`uv`](https://docs.astral.sh/uv/)
- **Docker** & **Docker Compose v2**
- **Node.js 20+** (for local frontend builds)

### PyPI Mirror Note

`pyproject.toml` configures a regional PyPI mirror (`https://package-mirror.liara.ir/repository/pypi/simple`) as the default `uv` index. Both `uv sync --locked` and CI depend on this mirror being reachable. If the mirror is unavailable in your environment, override it cleanly:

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

   > **Note:** In `ENVIRONMENT=production`, startup will fail fast if placeholder or weak secrets are detected, and `/docs`, `/redoc`, and `/openapi.json` are automatically disabled.

2. **(Optional) Configure bootstrap admin seeding:**

   ```bash
   cp .env.seeder.example .env.seeder
   ```

   Set `SEEDER_ADMIN_EMAIL`, `SEEDER_ADMIN_USERNAME`, and `SEEDER_ADMIN_PASSWORD` in `.env.seeder`.

3. **Build and start all services:**

   ```bash
   docker compose up -d --build
   ```

   To include **Tempo** for OpenTelemetry distributed tracing inside Grafana (`OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4318`):

   ```bash
   docker compose --profile tracing up -d --build
   ```

4. **Run database migrations:**

   ```bash
   docker compose exec app /app/.venv/bin/alembic upgrade head
   ```

5. **Seed an admin user (Windows PowerShell):**

   ```powershell
   .\seed_admin.ps1
   ```

## Compose Services & Ports

| Service | Host Port | Purpose |
| :--- | :--- | :--- |
| `nginx` | `127.0.0.1:80` | Public entry point (SPA + `/api/*`, `/health/*`, `/ws`) |
| `postgres` | `127.0.0.1:5432` | PostgreSQL 17 primary database |
| `adminer` | `127.0.0.1:8080` | Web-based PostgreSQL GUI (`Server: postgres`) |
| `redis` | `127.0.0.1:6379` | Sliding-window rate limit & WebSocket counter store |
| `rabbitmq` | `127.0.0.1:5672` / `15672` | AMQP broker & management UI |
| `mailpit` | `127.0.0.1:1025` / `8025` | Local SMTP capture & web inbox |
| `prometheus` | `127.0.0.1:9090` | Metrics scraper & rule evaluator |
| `loki` | `127.0.0.1:3100` | Structured log aggregation |
| `grafana` | `127.0.0.1:3000` | Dashboards, Alerting, Logs (`Loki`), Traces (`Tempo`), & Profiles (`Pyroscope`) |
| `tempo` *(profile: `tracing`)* | `127.0.0.1:3200` (internal `4318`) | OpenTelemetry trace store & OTLP/HTTP collector |
| `pyroscope` *(profile: `profiling`)* | `127.0.0.1:4040` | Continuous CPU profiling server & flamegraph store |

Internal-only services without published host ports: `app` (`8000`), `frontend` (`80`), `worker`, and `promtail`.

## Local Development (Without Full Stack Containers)

1. **Install dependencies:**

   ```bash
   uv sync --locked
   ```

2. **Start PostgreSQL (and Redis/RabbitMQ as needed):**

   ```bash
   docker compose up -d postgres redis rabbitmq
   ```

3. **Apply migrations:**

   ```bash
   uv run alembic upgrade head
   ```

4. **Run the API and worker locally:**

   ```bash
   uv run uvicorn app.main:app --reload
   uv run python -m app.worker
   ```

## Testing, Linting & Type Checking

Run the same checks enforced by GitHub Actions CI:

```bash
uv run ruff format .
uv run ruff check .
uv run mypy app
docker compose up -d postgres
uv run pytest -q --cov=app --cov-report=term-missing --cov-fail-under=75
```

Security & dependency checks:

```bash
uv run pip-audit
```

## Database Backups

PostgreSQL logical backups are handled by `scripts/backup_db.py` when `BACKUP_ENABLED=True`:

```bash
uv run python scripts/backup_db.py
```

## Additional Documentation

- `docs/ADR-token-storage.md` — Token storage and threat-model decision (`localStorage` vs `httpOnly` cookies)
- `docs/OBSERVABILITY_ALERTS.md` — Alert rules, thresholds, Prometheus/Loki querying, and Alertmanager routing
- `docs/ROADMAP.md` — Engineering roadmap and completed hardening phases
- `docs/VALIDATION_ROADMAP.md` — Security, load-testing, chaos drills, and systems validation roadmap
