# DevFlow Engineering Discovery & Decision Log

This document records architectural experiments, design decisions, trade-offs, test evidence, and revisit triggers across DevFlow. Each entry marks whether an approach is **kept in DevFlow's normal execution path**, **learning-only**, or **deferred**.

---

## Phase 6 — Advanced Architecture & System Boundaries

### 6.1 Modular Monolith Boundaries & Startup Composition

- **Status:** Kept in normal execution path
- **Problem:**
  As features grew (`auth`, `user`, `word`, `review`, `notification`, `job`, `health`), cross-module coupling and an oversized `app/main.py` (~171 lines) mixed composition-root wiring with raw RabbitMQ fanout consumption, inline admin seeding, and Sentry initialization.
- **Alternatives Considered:**
  1. **Keep everything flat/coupled in `app/main.py` and existing folders** — minimal diff, but `main.py` accumulates infrastructure loops and couples WebSocket push logic to `FastAPI`.
  2. **Aggressive domain-driven package rewrite (`domains/auth/...`, repositories, buses)** — heavy churn across imports and tests with little immediate benefit at DevFlow's current size.
  3. **Incremental boundary cleanup (Selected)** — preserve the working `routes → service → crud → models` layers and extract only real boundary leaks one at a time.
- **Selected Approach:**
  - Keep the layered modular monolith (`app/routes/`, `app/service/`, `app/crud/`, `app/models/`, `app/schemas/`, `app/security/`).
  - Extract the job-completed fanout consumer from `app/main.py` into `app/websockets/consumer.py` (`consume_job_completed(manager: ConnectionManager)`), decoupling it from the `FastAPI` object.
  - Centralize the shared `JOB_COMPLETED_EXCHANGE = "devflow_job_completed_fanout"` constant in `app/rabbitmq.py` so `app/worker.py` and `app/websockets/consumer.py` share a single source of truth.
  - Extract `_seed_initial_admin()` and `_init_sentry()` in `app/main.py` so `lifespan()` reads strictly as startup/shutdown orchestration.
- **Trade-offs & Failure Modes:**
  - *Pros:* Improves testability (the WebSocket consumer can be tested with just a `ConnectionManager`, without booting `FastAPI`), removes duplicate exchange-name strings, and avoids a disruptive folder-wide refactor.
  - *Cons:* All domains still share a single `SessionLocal` / SQLAlchemy `Base` metadata, so database-level isolation between domains is by convention rather than hard schema separation.
- **Verification / Tests:**
  - `tests/infra/test_lifespan.py` (lifespan configuration, reconnect + cancellation of `consume_job_completed`)
  - `uv run ruff check .` and full `uv run pytest` suite
- **Revisit Triggers:**
  - A domain requires independent database scaling/ownership, separate release cadence, or strict team-level isolation.

---

### 6.2 Authentication & Service Separation

- **Status:** Kept in-monolith *(service split explored conceptually; separate service deferred)*
- **Problem:**
  Evaluate whether authentication (`signup`, `login`, JWT issuance, refresh-token rotation, revocation) should remain inside the DevFlow monolith, move to a separately deployed Auth service, or be offloaded to an external Identity Provider (IdP).
- **Alternatives Considered:**
  1. **Keep authentication inside the modular monolith (Selected)** — `app/routes/auth.py`, `app/service/auth.py`, `app/security/jwt.py`, `app/security/password.py`, `app/deps/auth.py`.
  2. **Separately deployed Auth microservice** — separate container/repo/DB, cross-service HTTP/gRPC verification or JWKS key distribution.
  3. **External IdP (e.g., Auth0, Keycloak, Cognito)** — delegates credential storage and MFA/OAuth flows, introduces vendor lock-in or heavy container footprint and network dependency.
- **Selected Approach:**
  Keep authentication as a clean module boundary inside the monolith (`app/security/` + `app/service/auth.py` + `app/deps/auth.py`), while preparing for future external OAuth login in **Phase 13.3** rather than premature service splitting.
- **Trade-offs & Failure Modes:**
  - *Pros:* Zero extra network latency on every authenticated request, atomic DB transactions between users and refresh tokens, single secret-management surface (`SECRET_KEY`), and straightforward integration testing.
  - *Cons:* Auth traffic scales at the same unit as the rest of the API (`app` replicas), and any bug or `SECRET_KEY` compromise inside `app` affects the whole service.
- **Verification / Tests:**
  - `tests/auth/test_signup.py`, `tests/auth/test_login.py`, `tests/auth/test_refresh.py`, `tests/auth/test_token.py`, `tests/test_config.py`
- **Revisit Triggers:**
  - Multiple separate applications/services need unified SSO, or auth/credential workloads require strict network isolation and independent scaling from the vocabulary API.

---

### 6.3 Background Tasks, Jobs, Queues & Separate Worker Process

- **Status:** Kept in normal execution path
- **Problem:**
  Sending welcome and login notification emails inline during `/auth/signup` and `/auth/login` couples HTTP request latency and availability to external/slow email delivery and loses work if the API process restarts.
- **Alternatives Considered:**
  1. **Synchronous execution in the request handler** — simple, zero infra, but blocks responses and fails/drops notifications on transient errors.
  2. **FastAPI `BackgroundTasks` (in-process)** — returns HTTP response fast, but tasks live only in memory; a crash, deploy, or container restart loses pending jobs with no retry/audit trail.
  3. **Database-only polling queue** — durable without a broker, but adds continuous polling load on PostgreSQL and latency between poll intervals.
  4. **PostgreSQL `Job` table + RabbitMQ broker + dedicated `worker` service (Selected)** — PostgreSQL stores durable job state (`pending → running → succeeded/failed`), while RabbitMQ (`devflow_notifications`) delivers low-latency triggers to independent `worker` replicas.
  5. **Celery** — feature-rich, but heavier abstraction that hides raw AMQP semantics and lifecycle mechanics needed for learning.
- **Selected Approach:**
  - Persist each job in PostgreSQL (`app/models/job.py`, `app/crud/job.py`, `app/service/job.py`) before publishing `{"job_id": ...}` to RabbitMQ queue `devflow_notifications`.
  - Run `python -m app.worker` as a separate `worker` service in `docker-compose.yml`.
  - Use a fresh `SessionLocal()` per message in `_handle_message()`, claim jobs atomically with `FOR UPDATE SKIP LOCKED` (`claim_job`), enforce `max_retries` + backpressure check (`BACKPRESSURE_THRESHOLD = 100`), and run `recover_stale_jobs()` on worker startup (`lease_seconds = 300`).
  - Map delivery semantics intentionally per task type (at-least-once / duplicate-acceptable for welcome emails; idempotency keys intentionally skipped for now).
- **Trade-offs & Known Limitations:**
  - *Pros:* Survives API and worker restarts, supports horizontal worker scaling (`--scale worker=2`), and gives full job observability in SQL (`status`, `retry_count`, `error_message`, timestamps).
  - *Cons & Known Limits:*
    - Extra operational component (RabbitMQ) and dual-write coordination (DB commit before broker publish; mitigated by `recover_stale_jobs`, though a publish failure right after DB `pending` commit without worker reconnect still relies on recovery).
    - **Known bug deferred to Phase 7.2:** `RabbitMQ.consume()` wraps message handling in `async with message.process():` and catches exceptions inside the loop, so returning `False` from `process_job()` still acks the message instead of explicitly nack/requeueing on retry/backpressure.
    - **Stale-job recovery timing:** Currently runs at worker startup/reconnect rather than on a periodic timer while idle/connected.
- **Verification / Tests:**
  - `tests/job/test_job_crud.py`, `tests/job/test_job_service.py`, `tests/job/test_worker.py`, `tests/infra/test_rabbitmq.py`
  - CI Compose smoke test verifying signup creates a job that reaches `succeeded` via `worker`
  - Live multi-instance check (`docker compose up --scale app=2 --scale worker=2`)
- **Revisit Triggers:**
  - Phase 7.2 fix for explicit ack/nack driven by `process_job()` return value.
  - Adding side effects where duplicates are unacceptable (billing, external webhooks) → introduce idempotency keys/deduplication.
  - High retry/backpressure volume → add dead-letter exchanges (DLQ) with TTL backoff instead of immediate requeue, plus a periodic stale-lease sweeper.

---

### 6.4 Shared Infrastructure & Multi-Instance Behavior

#### 6.4.1 Redis-Backed Sliding-Window Rate Limiter
- **Status:** Promoted from educational experiment → **Kept in normal execution path**
- **Problem:**
  Process-local in-memory rate limiting breaks under `--scale app=2+`: each replica tracks its own counters (allowing `N × limit` requests across `N` replicas) and loses state on restart.
- **Alternatives Considered:**
  1. **Process-local in-memory dictionary** — zero external dependency, but inconsistent across multiple `app` instances.
  2. **Nginx `limit_req_zone` only** — fast edge protection, but fixed leaky-bucket behavior is coarser than per-route Python/config-driven windows and harder to test in `pytest`.
  3. **Redis sorted-set sliding window via atomic Lua script (Selected)** — shared across all replicas, atomic check-prune-insert (`_SLIDING_WINDOW_LUA`), collision-free `{now}:{uuid4}` members, and configurable failure policy (`RATE_LIMIT_FAIL_OPEN=True` allows traffic on Redis outage; `False` returns HTTP `503`).
- **Trade-offs & Failure Modes:**
  - *Pros:* Consistent global limits across replicas, immune to race conditions between `ZCARD` and `ZADD`, survives API restarts, and won't crash requests with HTTP `500` if Redis drops mid-flight.
  - *Cons:* Adds ~1ms Redis network hop per non-exempt request; when `RATE_LIMIT_FAIL_OPEN=True` (default), a Redis outage prioritizes availability over rate-limit enforcement.
- **Verification / Tests:**
  - `tests/infra/test_rate_limit.py` (baseline limits, Redis sliding window, same-timestamp collision, fail-open vs fail-closed `503`, `RedisError` runtime resilience)
- **Revisit Triggers:**
  - Traffic grows to where Python middleware overhead matters → push coarse DDoS/burst limits to Nginx/CDN while keeping fine-grained auth/user limits in Redis; flip `RATE_LIMIT_FAIL_OPEN=False` for strict brute-force protection if Redis HA is deployed.

#### 6.4.2 Reverse Proxy Trust & Client IP Resolution
- **Status:** Kept in normal execution path
- **Problem:**
  Blindly trusting `X-Forwarded-For` / `X-Forwarded-Proto` lets any client spoof their IP to bypass rate limits, while ignoring proxy headers makes every client appear as Nginx's Docker bridge IP (`172.x.x.x`), causing one user to rate-limit everyone.
- **Alternatives Considered:**
  1. **Uvicorn `--proxy-headers --forwarded-allow-ips="*"`** — overly permissive if containers are reachable directly, and splits proxy config out of app settings.
  2. **Custom `ProxyHeadersMiddleware` gated by `TRUSTED_PROXIES` CIDRs (Selected)** — restricts header trust to configured proxy subnets (`127.0.0.1/32,172.16.0.0/12`), walks `X-Forwarded-For` right-to-left skipping trusted proxies, validates `X-Forwarded-Proto` (`http`/`https` only), and executes outside `RateLimitMiddleware`. Paired with fixing `nginx/nginx.conf` so child `location` blocks inherit forwarding headers.
- **Trade-offs & Failure Modes:**
  - *Pros:* Blocks `X-Forwarded-For` header spoofing and works seamlessly behind Nginx in Docker Compose.
  - *Cons:* If deployed behind a new cloud load balancer/CDN whose IP range isn't in `TRUSTED_PROXIES`, rate limiting falls back to the proxy's peer IP until `TRUSTED_PROXIES` is updated.
- **Verification / Tests:**
  - `tests/infra/test_proxy_headers.py` (spoofing rejection, right-to-left parsing, trusted vs untrusted peer IP, proto sanitization)
- **Revisit Triggers:**
  - Deploying behind AWS ALB, Cloudflare, or Kubernetes Ingress → update `TRUSTED_PROXIES` or move edge IP extraction to the ingress layer.

#### 6.4.3 Multi-Instance WebSocket Notifications (RabbitMQ Fanout Exchange)
- **Status:** Kept in normal execution path
- **Problem:**
  `ConnectionManager` stores active WebSockets in process-local memory (`dict[int, list[WebSocket]]`). With `--scale app=2`, if `worker` notifies a single competing queue, `app-2` might consume the event while the user's WebSocket lives on `app-1`, silently dropping the real-time UI notification.
- **Alternatives Considered:**
  1. **Sticky sessions (`ip_hash`) in Nginx alone** — helps keep a client on one replica, but does not solve backend worker-to-`app` routing when events originate from separate `worker` processes.
  2. **Redis Pub/Sub** — very lightweight and already in the stack, though introduces another pub/sub pattern alongside RabbitMQ.
  3. **RabbitMQ Fanout Exchange (`devflow_job_completed_fanout`) (Selected)** — worker publishes once to the fanout exchange; each `app` replica opens a dedicated channel (`RabbitMQ.open_channel`) and binds an exclusive, auto-delete queue (`""`) in `consume_job_completed()`.
- **Trade-offs & Failure Modes:**
  - *Pros:* Works without sticky sessions or external WebSocket brokers; every `app` replica sees completion events and pushes to any matching local sockets, while auto-delete queues clean up automatically when an `app` replica stops.
  - *Cons:* Every `app` replica receives every job-completed broadcast (`O(N_replicas)` fanout); acceptable for notification payloads at small/medium scale, and notifications are ephemeral if the user has no active WebSocket at that moment.
- **Verification / Tests:**
  - `tests/infra/test_rabbitmq.py` (`publish_fanout`), `tests/infra/test_lifespan.py` (`consume_job_completed` reconnect + graceful cancel), `tests/notification/test_websocket.py`
  - Live test with `--scale app=2 --scale worker=2` confirming both `app-1` and `app-2` receive `job-completed` events
- **Revisit Triggers:**
  - Very high replica counts or high event throughput where broadcasting every event to all `app` nodes wastes CPU/bandwidth → shard by user/connection registry in Redis or move to a dedicated WebSocket gateway.

#### 6.4.4 Race-Safe Startup Admin Seeding
- **Status:** Kept in normal execution path *(upgrading to PostgreSQL-native upsert in Phase 7.1)*
- **Problem:**
  Check-then-insert (`get_user_by_email` → `create_user`) races when `app-1` and `app-2` boot concurrently, causing one instance to crash on a unique constraint violation (`IntegrityError`).
- **Alternatives Considered:**
  1. **One-shot init container / manual CLI run only** — eliminates startup races, but makes `docker compose up` less self-contained for local/CI workflows.
  2. **PostgreSQL `INSERT ... ON CONFLICT DO NOTHING`** — cleanest SQL atomic upsert, currently blocked while SQLite remains supported alongside PostgreSQL.
  3. **Catch `IntegrityError`, roll back, and re-check email in `create_admin()` (Selected for Phase 6.4)** — works identically on both SQLite and PostgreSQL.
- **Trade-offs & Failure Modes:**
  - *Pros:* Safe concurrent startup without changing Compose topology.
  - *Cons:* Relies on exception handling for control flow; if `username` collides on a different email, `IntegrityError` is properly re-raised, whereas concurrent identical email seeds recover cleanly.
- **Verification / Tests:**
  - `tests/infra/test_cli_seeder.py` (simulated concurrent `IntegrityError` recovery + re-raise on unrelated username conflict)
- **Revisit Triggers:**
  - **Phase 7.1 (next):** Once SQLite is removed, upgrade `create_admin()` to PostgreSQL `INSERT ... ON CONFLICT DO NOTHING`.

#### 6.4.5 Database Connection Pooling Across Replicas
- **Status:** Kept in normal execution path
- **Problem:**
  Each `app` and `worker` process maintains its own SQLAlchemy connection pool (`db_pool_size=5`, `db_max_overflow=10` = up to 15 DB connections per process). Scaling processes without budgeting connections risks exhausting PostgreSQL's `max_connections` (default `100`).
- **Alternatives Considered:**
  1. **Add PgBouncer immediately** — handles hundreds of client connections, but adds another container, auth/transaction-pooling constraints (`asyncpg` prepared-statement considerations), and operational complexity now.
  2. **Budget explicit per-process pool caps (Selected)** — keep `pool_size=5` + `max_overflow=10` (`2 app + 2 worker` = max `60` connections, safely below `100`).
- **Trade-offs & Failure Modes:**
  - *Pros:* Zero extra infrastructure right now while staying safely within PostgreSQL limits at current scale.
  - *Cons:* Hard ceiling once combined `app + worker` replica count exceeds ~6 processes under burst load.
- **Verification / Tests:**
  - Startup logs + DB pool Prometheus gauges (`DB_POOL_CHECKEDOUT`, `DB_POOL_SIZE`) + `tests/infra/test_lifespan.py`
- **Revisit Triggers:**
  - Scaling past ~5–6 total backend/worker processes or observing `QueuePool` timeouts (`DB_POOL_TIMEOUT`).

#### 6.4.6 Application-Data Caching & Process-Local Metrics
- **Application-Data Caching — Status:** **Explicitly Deferred (Phase 12.1)**
  - *Rationale:* Adding cache invalidation (`word` updates/reviews/deletes, pagination keys) before measuring slow queries introduces stale-data bugs prematurely. When dashboard/review analytics arrive in Phase 12.1, use Redis with user-scoped keys, short TTL + write invalidation, and PostgreSQL fallback.
- **Prometheus `/metrics` — Status:** **Acknowledged Limitation (Kept Per-Replica)**
  - *Rationale:* In-process `prometheus_client` counters/histograms are per-replica (`app-1`, `app-2`). In multi-instance deployments, Prometheus scrapes each replica target independently and aggregates with `sum by (...)` in PromQL/Grafana rather than sharing counters in Redis.

---

## Phase 7 — Production Hardening

### 7.1 Single Database Engine (PostgreSQL Only) & Local DB GUI

- **Status:** Kept in normal execution path *(upgrades Phase 2.1 decision `dev=SQLite / prod=PostgreSQL`)*
- **Problem:**
  Maintaining both SQLite (local/CI fallback) and PostgreSQL (Docker/CI/production) caused real behavioral drift (SQLite ignores `VARCHAR` column limits, uses different `IntegrityError` diagnostics, and forced exception-based fallback in `create_admin()`), doubled the CI test matrix, and left `app.db` artifacts in the repo.
- **Alternatives Considered:**
  1. **Keep dual SQLite + PostgreSQL support** — zero-setup local tests without Docker, but keeps engine drift and blocks PostgreSQL-specific SQL (`INSERT ... ON CONFLICT`, `SELECT ... FOR UPDATE`, strict column widths).
  2. **PostgreSQL-only everywhere (Selected)** — remove `aiosqlite` and SQLite engine branches, update `create_admin()` to PostgreSQL `INSERT ... ON CONFLICT (email) DO NOTHING`, run a single `test-postgresql` CI job, and pair Compose with a lightweight DB GUI.
- **Database GUI Choice (Adminer vs. pgAdmin 4):**
  - **Adminer (`adminer:4`) (Selected):** ~40–90 MB image, single PHP process, boots instantaneously, bound to `127.0.0.1:8080` with `ADMINER_DEFAULT_SERVER=postgres` (`README.md` access docs deferred to Phase 7.6).
  - **pgAdmin 4 (`dpage/pgadmin4`):** Heavier (~400–500+ MB image, higher RAM, login DB + volume required), useful when visual `EXPLAIN` plans or saved multi-server workspaces are needed.
- **Trade-offs & Limitations:**
  - *Pros:* Eliminates SQLite/PostgreSQL schema and constraint drift, halves CI test runtime, and enables PostgreSQL-native locking/upsert queries cleanly starting in Phase 7.1–7.2.
  - *Cons / Limitations:* Local `uv run pytest` now requires PostgreSQL running (via Docker Compose `postgres` service), and `tests/conftest.py` resets tables via `drop_all` on `settings.database_url`. Adminer is stateless (no saved query history across container restarts).
- **Verification / Tests:**
  - `tests/infra/test_cli_seeder.py` (`test_create_admin_is_idempotent_on_duplicate_email`, `test_create_admin_reraises_unrelated_username_conflict`)
  - Single CI `test-postgresql` job (`alembic upgrade head` + `pytest -q`) + `test-docker-smoke`
- **Revisit Triggers:**
  - Need visual query-plan tuning (`EXPLAIN ANALYZE` graphs) or persistent shared SQL notebooks → swap or add pgAdmin 4; need isolated persistent dev data alongside local `pytest` → point tests at a separate `devflow_test` database.

---

## Phase 13 ? Account Identity, Verification & Recovery

### 13.3 Google OAuth / OIDC Login (`authlib` vs. Hand-Rolled)

- **Status:** Kept in normal execution path
- **Problem:**
  Adding "Continue with Google" requires full Authorization Code + PKCE (`S256`) flow, CSRF `state` and OIDC `nonce` binding, JWKS signature verification, `iss`/`aud`/`exp`/`email_verified` validation, and safe linking to local accounts ? without introducing auth cookies or exposing JWTs in callback redirect URLs (`docs/ADR-token-storage.md`).
- **Alternatives Considered:**
  1. **Roll OAuth2 + OIDC token verification by hand (`httpx` + manual PKCE + custom JWT/JWKS checks)** ? minimal dependency count, but easily introduces subtle cryptographic or protocol flaws (missing `nonce` verification, improper JWK key-rotation handling, algorithm confusion, or weak `code_challenge` encoding).
  2. **`authlib` high-level Starlette `OAuth` + `SessionMiddleware`** ? concise route handlers, but relies on cookie-based `request.session` (requiring `itsdangerous` and introducing server/cookie session state alongside a Bearer-only SPA).
  3. **`authlib` (`AsyncOAuth2Client` + `authlib.jose.jwt` + `CodeIDToken`) + Redis state/exchange store (Selected)** ? delegates PKCE challenge/verifier handling, token exchange, JWK set parsing, RSA/EC signature verification, and OIDC claim validation (`CodeIDToken`) to `authlib`, while storing short-lived single-use `state`/`nonce`/`code_verifier` (`600s`) and one-time SPA `exchange_code` (`60s`) in Redis.
- **Selected Approach & Security Invariants:**
  - Store only `(provider, provider_subject)` in `oauth_accounts` (`ON DELETE CASCADE`, unique constraint on `(provider, provider_subject)`); **never** persist Google `access_token` or `refresh_token`.
  - Allow passwordless signups via nullable `User.password_hash` and expose `has_password: bool` on `UserResponse` so Google-only users can set an initial local password in Profile (`PATCH /api/v1/users/me`).
  - Require `email_verified is True` in the verified Google ID token; auto-link only when an existing DevFlow user has that exact email **and** `email_verified == True`, rejecting unverified-email collisions with HTTP `409`.
  - Redirect browser callbacks to `/auth/callback?code=<60s-single-use-code>` and exchange via `POST /api/v1/auth/google/exchange` for `TokenResponse`, keeping DevFlow access/refresh JWTs out of URLs, browser history, and proxy logs.
- **Trade-offs & Limitations:**
  - *Pros:* Eliminates cookie/CSRF session middleware across `--scale app=2+` replicas, guarantees strictly single-use OAuth `state` and `exchange_code` consumption via Redis, and uses battle-tested `authlib` JOSE/OIDC primitives.
  - *Cons:* Fetches Google JWKS over HTTPS at verification time (acceptable at login frequency; can add short Redis/in-memory JWKS TTL caching if traffic scales), and OAuth login requires Redis availability (fail-closed `503`).
- **Verification / Tests:**
  - `tests/auth/test_oauth.py` (login redirect + PKCE/state storage, RS256 signed `id_token` validation, tampered/expired/wrong-nonce token rejection, `email_verified=False` rejection, new-user + username collision handling, verified vs. unverified linking collisions, single-use 60s exchange code, setting initial local password)
- **Revisit Triggers:**
  - Adding multiple OIDC providers (GitHub, Microsoft, Apple) with non-OIDC userinfo endpoints ? promote provider config/metadata registry into an extensible provider map and cache provider JWKS responses.
