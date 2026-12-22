# DevFlow Roadmap

Reusable full-stack starter and engineering reference app (originally built around an English-learning `Word` / `Review` domain to learn real-world software engineering).

> **Note:** Ongoing English-learning product development (Phases 9–12 and beyond) continues in the sibling **WordFlow** repository, branched with full git history at tag `v0.13.0`. This repository stays focused as the reusable template/reference base.

## Principles

- Learning and understanding take priority over fast shipping and monetization.
- Treat the project as a realistic engineering learning environment, not merely a list of product features.
- Do not assume a concept is unnecessary because DevFlow has few or no users. Surface relevant options first, explain them, and let me decide what to implement.
- Implement features incrementally. Do not implement every feature in a phase at once.
- Each feature follows a vertical slice where appropriate: model → migration → database operations → service logic → API schema and route → tests → commit.
- Routes handle HTTP concerns; services handle business logic; database operations handle persistence.
- Use explicit configuration, migrations, automated tests, and consistent error handling.
- Before recommending a design, inspect the existing code and tests. Do not assume something is missing without verifying it.
- Distinguish between: implemented, tested for a stated scope, understood, and production-hardened. These are different states.
- For meaningful design decisions, compare reasonable alternatives, their trade-offs, failure modes, security implications, and scaling behavior.
- Avoid unnecessary complexity, but do not hide advanced approaches merely because they may be overkill for a small app.
- Do not introduce queues, caches, microservices, or abstractions without explaining their purpose and alternatives first. Educational experiments are allowed when clearly identified as experiments.
- Every completed task should be understood, tested, and committed before moving to an unrelated task.
- Do not modify files, write project code, or execute implementation changes unless I explicitly ask for implementation. Discussion, investigation, review, and planning are not implementation permission.
- Consult `docs/ROADMAP.md` for the project roadmap and existing plans.

## Definition of done

For each implementation task, where relevant:

- [ ] Database changes have an Alembic migration.
- [ ] Input validation and expected error responses are implemented.
- [ ] Authentication and resource ownership are checked.
- [ ] Automated tests cover normal behavior and important failure cases.
- [ ] Ruff and the relevant test suite pass.
- [ ] The implementation, alternatives, and important design decisions are understood.
- [ ] Failure behavior and important limitations are documented.
- [ ] Changes are committed separately from unrelated work.

For infrastructure or architecture experiments, the definition of done should instead include a documented goal, comparison with alternatives, a reproducible experiment, test evidence, and a decision about whether the experiment belongs in DevFlow's main architecture.

---

## Phase 0: Foundation

### 0.1 Finish user management

- [x] Signup and login.
- [x] JWT authentication and protected current-user endpoint.
- [x] Test infrastructure and initial authentication tests.
- [x] Custom exceptions and exception handlers.
- [x] Finish updating the current user's profile.
- [x] Implement account deletion with correct handling of dependent records.
- [x] Consolidate current-user functionality around `/users/me`; avoid maintaining duplicate endpoints unnecessarily.

### 0.2 Configuration

- [x] Introduce centralized application settings.
- [x] Load database URLs and secrets from environment variables.
- [x] Add `.env.example` without real credentials.
- [x] Keep development and production configuration separate from application logic.
- [x] Ensure secrets are not committed to Git.

### 0.3 Database and migrations

- [x] Configure Alembic to discover all SQLAlchemy models through `Base.metadata`.
- [x] Generate and apply the initial migration.
- [x] Verify that a fresh database can be created entirely from migrations.
- [x] Understand the difference between a model change and a database migration.

### 0.4 Testing and automation

- [x] Add tests for duplicate usernames and emails.
- [x] Add tests for invalid credentials and protected endpoints.
- [x] Test invalid, expired, and missing access tokens.
- [x] Ensure database state is isolated between tests.
- [x] Fix the existing Ruff violations so `ruff check .` passes.
- [x] Add a GitHub Actions workflow that runs Ruff and pytest.
- [x] Understand the difference between unit tests and API integration tests.

**Exit criteria:** Authentication and user management work reliably, configuration is externalized, and tests run automatically.

---

## Phase 1: Vocabulary learning

Build the smallest useful learning feature first. Add improvements one at a time.

### 1.1 Basic vocabulary

- [x] Define the `Word` model: English word, meaning, example sentence, user ID, creation timestamp.
- [x] Create the corresponding migration.
- [x] Implement database operations for creating and retrieving words.
- [x] Add `POST /words` to create a word.
- [x] Add `GET /words` to list the current user's words.
- [x] Validate requests and return appropriate error responses.
- [x] Add tests for creation, listing, validation, and authentication.

### 1.2 Complete vocabulary CRUD

- [x] Add `GET /words/{word_id}`.
- [x] Add `PATCH /words/{word_id}`.
- [x] Add `DELETE /words/{word_id}`.
- [x] Ensure users cannot access or modify another user's words.
- [x] Add tests for missing words, invalid updates, and cross-user access.

### 1.3 Search and pagination

- [x] Add word search using a query parameter.
- [x] Add pagination using `limit` and `offset`.
- [x] Set reasonable maximum page sizes.
- [x] Add indexes only where the query patterns justify them.
- [x] Inspect generated SQL and understand how indexes affect queries.

### 1.4 Word review

- [x] Add a review endpoint, such as `POST /words/{word_id}/review`.
- [x] Define a clear review-rating scheme.
- [x] Store the review result and update the next review date.
- [x] Implement a simple spaced-repetition scheduling algorithm.
- [x] Add `GET /words/due` to retrieve words ready for review.
- [x] Test scheduling rules and boundary cases.

Keep vocabulary content separate from review logic where practical. Review history may later become its own table for statistics and progress analysis.

**Exit criteria:** A learner can maintain a vocabulary list, search it, review words, and retrieve words due for review.

---

## Phase 2: Production foundation

Harden the working vocabulary application before introducing external AI services.

### 2.1 PostgreSQL and Docker

- [x] Set up PostgreSQL using Docker Compose.
- [x] Configure the application to connect through `DATABASE_URL`.
- [x] Apply all Alembic migrations to a fresh PostgreSQL database.
- [x] Verify that tests work against PostgreSQL.
- [x] Dev and tests run on SQLite for the fast local loop; production and a dedicated CI job run the same test suite against PostgreSQL. Both must stay green, and in Phase 2 we decide whether tests permanently move to PostgreSQL.

### 2.2 Production configuration and deployment

- [x] Create a production Docker image.
- [x] Configure secrets and environment variables outside the image.
- [x] Configure a reverse proxy and HTTPS.
- [x] Add liveness and readiness health-check endpoints.
- [x] Verify that the application can restart without losing persistent database data.

### 2.3 Reliability and observability

- [x] Add structured application logging.
- [x] Include request identifiers to trace errors across requests.
- [x] Handle unexpected errors without exposing internal details to clients.
- [x] Understand connection pooling and configure it appropriately.
- [x] Add rate limiting to sensitive endpoints.
- [x] Extend CI to test against PostgreSQL.
- [ ] Add structured logging metadata contract (severity, service, environment, request_id, trace/span id, event/identity fields, and entity fields). DEFERRED
- [ ] Add HTTP request/sec, error rate, and latency metrics, with a documented way to view them. DEFERRED
- [x] Add a health/readiness check set that bypasses rate limiting.
- [x] Document trusted reverse-proxy/client-IP extraction policy for rate limiting and logs.
- [ ] Validate connection pool behavior and database failover/readiness behavior under load. DEFERRED

### 2.4 Security review

- [ ] Review authorization for every user-owned resource. DEFERRED
- [ ] Check password handling, token expiry, and secret management. DEFERRED
- [x] Validate user input and request sizes.
- [ ] Verify that logs do not contain passwords, tokens, or other secrets. DEFERRED
- [x] Document and verify the trusted reverse proxy/client-IP extraction policy used for rate limiting and logging.
- [ ] Verify that secrets, tokens, and personal data are not exposed in logs, error responses, or monitoring. DEFERRED

**Exit criteria:** The core application is repeatable to set up and tested against its intended database engines. Further hardening and operations learning are explicit tasks below; do not interpret the existing completed checkboxes as proof of production readiness.

---

## Phase 3: Verify, harden, and understand the existing backend

Purpose: close important correctness and security gaps in the current application before building the UI. Do one small checkpoint at a time. Do not mark a checkpoint complete merely because code exists; inspect behavior and tests.

### 3.1 Establish an evidence-based baseline

- [x] Run the existing lint and test suites and record the results for SQLite and PostgreSQL.
- [x] Map routes → services → CRUD/database operations → models and identify unclear or duplicated responsibilities.
- [x] Check that every completed roadmap item has test evidence appropriate to its claim.
- [x] Review the middleware test fixture and replace fragile dependence on Starlette's internal middleware stack with a stable test seam.
- [x] Add missing tests for important negative paths, database failures, ownership boundaries, and state consistency.
- [x] Check which migration paths are actually exercised in CI, including creating a fresh database from migrations.
- [ ] Produce a short architecture diagram and a list of known limitations. DEFERRED
- [x] Remove unused `get_users()` CRUD function from `app/crud/user.py` or document its intended future use.
- [x] decide if migration `53a4e85cfa1a_user_set_created_at_default.py` is needed or not.
- [x] Record the current CI test results and stable test-seam status for both SQLite and PostgreSQL.

### 3.2 Authorization and administrative roles

- [x] Verify whether the existing `role` field is used in authorization decisions or is currently only stored as data.
- [x] Define the initial role model and the exact actions regular users and administrators may perform.
- [x] Add an Alembic migration and model changes if the role model needs adjustment.
- [x] Implement a minimal admin-only operation that demonstrates role-based authorization (for example, listing safe user summary fields without exposing password hashes).
- [x] Define a safe way to bootstrap an administrator; public signup must never let a caller assign their own privileged role.
- [x] Add an admin route (e.g., `GET /admin/users` or similar) to justify the admin role's existence.
- [x] Add tests for unauthenticated access, ordinary users attempting admin actions, administrators accessing permitted actions, and attempts to escalate privileges.
- [x] Review authorization for every route involving user-owned resources, including nested resources.

### 3.3 Authentication and token lifecycle upgrade

- [x] Compare authentication/session approaches: short-lived stateless access tokens, refresh tokens with rotation, database-backed sessions, access-token revocation lists, and external identity providers.
- [x] Document token expiry, logout semantics, password-change behavior, token compromise response, and relevant threat assumptions.
- [x] Implement short-lived access tokens with refresh token rotation.
- [x] Add refresh token storage, rotation, expiry, revocation, and reuse detection.
- [x] Add a `POST /auth/logout` endpoint that revokes the refresh token.
- [x] Add tests for token refresh, logout, expired refresh token, reused refresh token, and revoked token.
- [x] Ensure password change invalidates existing refresh tokens where appropriate.

### 3.4 Review history table (data integrity for Phase 12)

- [x] Design a `WordReview` table: `word_id`, `user_id`, `rating`, `interval_before`, `interval_after`, `reviewed_at`.
- [x] Add Alembic migration to create the `WordReview` table.
- [x] Modify review flow to insert a `WordReview` row on each review while keeping `interval_days` and `next_review_at` as a materialized snapshot.
- [x] Add tests for review history creation and retrieval.
- [x] Document that this table is required for Phase 12 review dashboard and accuracy statistics.

### 3.5 API usability and security hardening

- [x] Add pagination metadata (`total`, `offset`, `limit`) to `GET /words` response.
- [x] Add CORS middleware with explicitly configured allowed origins.
- [x] Add request body size limit to prevent payload-based DoS.
- [x] Make `debug` an explicit opt-in environment variable (not derived from `environment != "production"`).
- [x] Add tests for pagination metadata, CORS preflight, oversized request rejection, and debug mode behavior.

### 3.6 Error monitoring, backups, and operational procedures

- [x] Add basic error monitoring SDK initialization (e.g., Sentry) gated by environment variable.
- [x] Implement database backup strategy using `pg_dump` or equivalent for the deployment target. DEFERRED advanced concepts
- [ ] Document backup schedule, retention, and storage location. DEFERRED
- [ ] Perform a documented restore/recovery exercise locally. DEFERRED
- [x] Add application startup/shutdown logging and connection pool metrics.
- [ ] Document known limitations, operational procedures, and steps to take when the service is unhealthy. DEFERRED
- [x] Verify that secrets, personal data, tokens, and sensitive AI inputs are not unnecessarily exposed in logs or monitoring.

### 3.7 Advanced observability: metrics collection and visualization

- [x] Instrument app with `prometheus_client` (connection pool stats, request counts, error rates, request duration).
- [x] Expose `/metrics` endpoint in Prometheus text format (explore more security options later).
- [x] Add Docker Compose service for Prometheus (local dev).
- [x] Add Docker Compose service for Grafana (local dev).
- [x] Configure Prometheus to scrape the `/metrics` endpoint.
- [x] Create Grafana dashboard for pool stats, request rate, error rate.
- [x] Document alerting thresholds (pool exhaustion, high error rate, slow requests). Deferred
- [x] Add tests for `/metrics` endpoint.


**Exit criteria:** The core application is hardened, observable, and recoverable. The `WordReview` table exists to support Phase 12. Admin role and authorization are tested. Token lifecycle supports revocation.

---

## Phase 4: Functional UI

Build a simple web frontend that matches the existing API. Not flashy; purpose is to exercise the API end-to-end.

### 4.1 UI foundation

- [x] Explore what concepts you should deal and care and what concepts you should avoid or defer.
- [x] Choose a frontend framework or plain HTML/JS (keep it simple).
- [x] Set up frontend build/dev tooling if applicable.
- [x] Configure CORS to allow the frontend origin during development.

### 4.2 Authentication UI

- [x] Signup page that calls `POST /auth/signup`.
- [x] Login page that calls `POST /auth/login` and stores the token.
- [x] Logout button that calls `POST /auth/logout`.
- [x] Protected route redirect when not authenticated.

### 4.3 Vocabulary UI

- [x] Word list page that calls `GET /words` with search and pagination.
- [x] Word creation form that calls `POST /words`.
- [x] Word detail/edit page that calls `GET /words/{word_id}` and `PATCH /words/{word_id}`.
- [x] Word deletion that calls `DELETE /words/{word_id}`.

### 4.4 Review UI

- [x] Due words page that calls `GET /words/due`.
- [x] Review submission form that calls `POST /words/{word_id}/review`.

### 4.5 Profile UI

- [x] Profile page showing current user info from `GET /users/me`.
- [x] Profile edit form for username, phone, password via `PATCH /users/me`.
- [x] Account deletion via `DELETE /users/me`.

### 4.6 Test the UI(expand this)

**Exit criteria:** A user can complete the full vocabulary learning flow through the UI: signup, login, add words, review due words, view profile, and logout.

---
## Phase 5: Notification Systems

### 5.1 Welcome Email Notification


- [x] Create `app/service/notification.py` — `send_welcome_email(email, username)` function that `print()` logs `"Welcome email to {username} ({email})"`
- [x] Verify function is importable from `app.service.notification`
- [x] Modify `app/service/user.py` — `signup()` invokes `send_welcome_email(user.email, user.username)` before returning JWT tokens
- [x] Test signup via `POST /auth/signup` — console outputs the log line
- [x] Signup via curl or browser — check console output confirms email function ran
- [x] Signup response time unaffected (email is synchronous, blocking)

---
### 5.2 WebSocket Notifications

#### Backend
- [x] `@app.websocket("/ws/notifications")` endpoint in `app/routes/notification.py`
- [x] JWT auth via query param (`?token=...`) — validated once at connect, rejected with code 4001 if invalid
- [x] Accept connection, register in `ConnectionManager`, close on `WebSocketDisconnect`
- [x] Ping/pong keep-alive loop (`ping_interval` 30s, `pong_timeout` 10s)
- [x] `ConnectionManager` in `app/websockets/manager.py` — tracks connections per `user_id`, pushes notifications
- [x] `send_notification_to_user(user_id, message)` in `app/service/notification.py`
- [x] Nginx `/ws` location with `Upgrade`/`Connection: upgrade` headers
- [x] Component tests for auth, connect, routing, disconnect cleanup

#### Frontend
- [x] `connectWebSocket(token, onMessage)` in `frontend/src/api.js` with `VITE_WS_URL`
- [x] Auto-reconnect on close with exponential backoff (max 5 attempts, up to 30s)
- [x] `disconnect()` / `reconnect()` methods on connection object
- [x] Wire WebSocket into `AuthContext.jsx` — connects on login, closes on logout
- [x] Notification state with auto-dismiss after 5 seconds
- [x] `NotificationBell.jsx` — bell icon with unread badge, dropdown on click
- [x] Integrate `<NotificationBell />` into `Navbar.jsx`
- [x] `VITE_WS_URL` in `frontend/.env.example`
- [x] `/ws` proxy in `frontend/vite.config.js`

## Phase 6: Advanced architecture and system boundaries

Explore architectural concepts without prematurely rewriting the working system.

### 6.1 Modular monolith and system boundaries

- [x] Draw module boundaries for the current application (auth, user, word, review, health).
- [x] Identify cross-module imports and coupling that make testing or future change difficult.
- [x] Improve one boundary at a time, preserving behavior with tests; avoid a large folder-only refactor.
- [x] Document when an abstraction improves isolation/testability and when it merely adds indirection.

### 6.2 Authentication and service separation

- [x] Compare keeping authentication inside the modular monolith, extracting it into a separately deployed service, and using an external identity provider.
- [x] Compare deployment independence, data ownership, network failure modes, authorization propagation, secret management, testing complexity, and operational cost.
- [x] Learn the difference between a Python module, a separate process, a separately deployed service, and a microservice.
- [x] Create a small architecture experiment or diagram that demonstrates a chosen boundary without prematurely rewriting the working authentication system.
- [x] Decide whether an actual separate service is justified for DevFlow or whether a clean module boundary teaches the relevant concept more safely. (keeping current state)

### 6.3 Background tasks, jobs, queues, and workers

- [x] Compare synchronous request processing, FastAPI `BackgroundTasks`, a separate worker process, a database-backed queue, Redis-backed queues, and broker-based systems.
- [x] Understand the difference between a job queue, a message broker, a consumer, a worker, and a scheduler.
- [x] Compare durability, delivery semantics, ordering, retries, backpressure, observability, and operational complexity.
- [x] Design a job lifecycle with explicit states such as pending, running, succeeded, and failed, plus timestamps and safe error information.
- [x] Learn idempotency and design how retries or duplicate deliveries avoid applying the same effect twice.
- [x] Learn timeout, retry/backoff, maximum attempts, cancellation, graceful shutdown, and failed-job inspection/recovery.
- [x] Select one small, meaningful workload (welcome/login email jobs) and implement it incrementally using PostgreSQL + RabbitMQ.
- [x] Test worker crashes, duplicate delivery, retry exhaustion, partial failure, and recovery from a queued job.
- [x] Fix `worker_loop()` DB session lifecycle: open a fresh `SessionLocal()` per message inside `RabbitMQ.consume()` instead of sharing one long-lived session across all jobs (`PendingRollbackError`/stale state risk).
- [x] Recover stale `running` jobs: if a worker crashes mid-job after `claim_job()`, redelivered messages currently get ACK'd and dropped because `claim_job()` only matches `pending` — add lease/timeout recovery for stuck `running` jobs.
- [x] Pass real client `ip` and `device` metadata (or remove unused fields) instead of hardcoded `"ip", "device"` strings in `worker.py` login email jobs.
- [x] Harden `_consume_job_completed()` in `app/main.py`: use a dedicated channel/reconnect loop and track/cancel the background task cleanly on shutdown.
- [x] Add a `worker` service to `docker-compose.yml` so `docker compose up` runs the full background-job pipeline without manual `docker compose exec`.
- [x] Add automated tests for `worker_loop()`, `RabbitMQ.consume()`, and stale-`running` crash recovery.
- [x] Document which parts would change with multiple workers or application instances.
- [x] Do not add a queue to simple work that should remain synchronous without first explaining the actual benefit.

### Decisions recorded (Phase 6.3)
- Queue backend: PostgreSQL + RabbitMQ
- Delivery semantics: at-least-once and at-most-once as options, mapped per task type
- Job lifecycle: pending → running → succeeded/failed (cancelled skipped)
- Idempotency: skipped (duplicate welcome emails acceptable)
- Retry: max_retries field, configurable per job
- Error message: stored on failed jobs
- Backpressure threshold: 100 pending jobs
- Multi-worker scaling: RabbitMQ round-robins deliveries (`prefetch_count=1`) and PostgreSQL `claim_job()` / `recover_stale_running_jobs()` use `FOR UPDATE SKIP LOCKED`, so multiple `worker` processes safely avoid double-claiming; high-load backpressure would benefit from a delay/DLQ mechanism instead of immediate requeue churn, and silent mid-run crashes still need a periodic reconciler if active workers don't reconnect.
- Multi-app-instance impact (bridging into Phase 6.4): `devflow_job_completed` is currently a competing-consumer queue and `ConnectionManager` holds WebSockets in process-local memory—with multiple `app` instances, a completion event delivered to `app-2` cannot reach a user's WebSocket connected to `app-1` without a fanout/pub-sub layer (e.g., RabbitMQ fanout exchange or Redis Pub/Sub). Startup `create_admin()` seeding and in-memory middleware state also require coordination in Phase 6.4.

### 6.4 Shared infrastructure and multi-instance behavior

- [x] Run the application in more than one instance locally and identify which current features rely on process-local state.
- [x] Implement and test Redis-backed rate limiting as a labeled educational experiment. Compare with the in-memory version; document trade-offs; decide whether to keep or revert. Decide the failure policy when Redis is unavailable (fail-open allows traffic unprotected; fail-closed blocks it).
- [x] Harden `RateLimitMiddleware` + `app/redis.py`: catch `RedisError` at runtime so a Redis drop after startup doesn't trigger HTTP 500s, add Redis healthcheck/reconnect logic in `docker-compose.yml` + `app/redis.py`, make sliding-window check+add atomic (Lua script/pipeline), and fix `zadd({str(now): now})` same-timestamp key collision.
- [x] Define trusted reverse-proxy/client-IP handling for the actual deployment topology, and restrict `ProxyHeadersMiddleware` (`X-Forwarded-Proto`) to trusted proxy IPs only.
- [x] Compare caching options and learn cache keys, TTLs, invalidation, stale data, and cache failure behavior before caching any data.
- [x] Learn how database pooling and connection limits interact with multiple application instances.
- [x] Explore readiness, graceful shutdown, duplicate jobs, and distributed coordination without assuming a broker solves every concurrency problem.
- [x] Test RabbitMQ worker scaling with multiple application instances.
- [x] Make startup admin seeding race-safe: `create_admin` is check-then-insert; two instances seeding concurrently crash on the unique constraint (catch `IntegrityError`, or `ON CONFLICT DO NOTHING` / advisory lock / one-shot init container).

### Decisions recorded (Phase 6.4)
- Rate limiter backend: Keep Redis-backed sliding window (shared state across instances, survives restarts; trade-off vs in-memory is a ~1ms Redis hop + external dependency) using an atomic Lua script and unique `{now}:{uuid}` members.
- Rate limiter failure policy: Configurable via `RATE_LIMIT_FAIL_OPEN` (default `true`: fail-open with warning log to prioritize availability; set `false` to fail-closed with HTTP `503`).
- Reverse proxy & client IP: Restrict `X-Forwarded-Proto` (`http`/`https` only) and `X-Forwarded-For` / `X-Real-IP` to `TRUSTED_PROXIES` CIDRs (default `127.0.0.1/32,172.16.0.0/12`), parsing `X-Forwarded-For` right-to-left to block IP spoofing, running `ProxyHeadersMiddleware` outside `RateLimitMiddleware`, and fixing `nginx/nginx.conf` header inheritance across HTTP `location` blocks.
- Startup admin seeding: `create_admin()` catches `IntegrityError`, rolls back, and re-checks email so concurrent startups recover cleanly across both SQLite and PostgreSQL.
- Multi-instance scaling & WebSockets: Verified `docker compose up --scale app=2 --scale worker=2` (removed fixed `container_name` and host port `8000` on `app` in favor of `expose: ["8000"]` behind Nginx). Switched `devflow_job_completed` to fanout exchange `devflow_job_completed_fanout` with exclusive auto-delete queues per `app` instance so WebSocket notifications reach users regardless of which `app` instance holds their socket. Prometheus `/metrics` remains process-local per replica.
- DB pooling: Keep `db_pool_size=5` + `db_max_overflow=10` (max 15 connections/process; `2 app + 2 worker` = max 60 under PostgreSQL's 100 default); introduce PgBouncer if instance count grows significantly.
- App-data caching: Deferred to Phase 12.1 (measure dashboard/query latency first; when added, use Redis with user-scoped keys, short TTL + write invalidation, and PostgreSQL fallback).

### 6.5 Architecture review and decision record

- [x] For each experiment, record the problem, alternatives, selected approach, trade-offs, tests, and what would make us revisit the decision.
- [x] Keep an engineering discovery/decision log (a separate `docs/ENGINEERING_DISCOVERY.md` can be created when explicitly requested).
- [x] Mark experiments as learning-only unless they have a clear reason to become part of DevFlow's normal execution path.
- [x] Record Phase 6.3 decision log: PostgreSQL + RabbitMQ choice, delivery semantics mapping, idempotency skip rationale.

**Exit criteria:** You can explain the system boundaries and the trade-offs between in-process code, separate processes, queues, brokers, and separately deployed services, and you have tested at least one meaningful worker/job flow.

---
## Phase 7: Production hardening

Purpose: close the correctness, security, observability, and tooling gaps identified in the pre-launch audit, and consolidate on a single database engine. Work through it one issue at a time; each fix follows the usual vertical-slice definition of done. This phase upgrades earlier decisions rather than rewriting their history.

### 7.1 Single database engine (PostgreSQL only)

- [x] Add a PostgreSQL GUI to the local stack: compare **pgAdmin** vs **Adminer** (weight, features, auth, persistence) and add the chosen one as a Docker Compose service so schema/data/querying are inspectable without `psql`.
- [ ] Give the GUI a persistent config and a documented access path (localhost port, credentials) in the README. (`ADMINER_DEFAULT_SERVER=postgres` config done; README update deferred to Phase 7.6)
- [x] Remove SQLite support: drop the `aiosqlite` dependency, remove the SQLite engine/`PRAGMA foreign_keys` branch in `app/database.py`, delete the `app.db` artifact, remove the SQLite fallback in the test fixtures, and upgrade `create_admin()` in `app/cli.py` to PostgreSQL `INSERT ... ON CONFLICT DO NOTHING`.
- [x] Update CI to a single PostgreSQL test job (remove the separate SQLite job); confirm `uv run pytest` and `alembic upgrade head` both run against PostgreSQL only.
- [x] Document the rationale and limitations: one engine removes SQLite/PostgreSQL behavioral drift (e.g., SQLite ignores `VARCHAR` length while PostgreSQL enforces it), halves the test matrix, and simplifies reasoning about production.
- [x] Note this as an upgrade to the Phase 2.1 decision (dev=SQLite/prod=PostgreSQL) without rewriting that completed checklist.

### 7.2 Correctness and data integrity

- [x] Map database `IntegrityError` → HTTP 409 in the exception handlers, and make signup/word-creation race-safe (unique constraints + constraint handling instead of check-then-insert alone).
- [x] Add a database unique constraint on `words(user_id, word)` with a migration; enforce "one word per user" at the database level.
- [x] Validate username and email length against the actual DB column widths (`String(50)` / `String(255)`), closing the local-SQLite-passes/prod-PostgreSQL-500s gap; reject blank/whitespace-only usernames (`UserCreate`/`UserUpdate`), and remove input phone format validation from `UserResponse` so serialization cannot 500 on non-standard stored values.
- [x] Allow clearing optional user fields (`phone: null`) in `PATCH /users/me` using `model_fields_set` (matching `update_word`) instead of ignoring `None` in `app/crud/user.py`.
- [x] Make refresh-token rotation race-safe under concurrent `POST /auth/refresh` requests (`SELECT ... FOR UPDATE` or conditional `UPDATE ... WHERE revoked_at IS NULL`).
- [x] Make password change + refresh-token revocation atomic (single transaction); if revocation fails, the password change must not have silently persisted.
- [x] Make the review flow atomic: word state update and `WordReview` history insert in one transaction so a crash cannot split them.
- [x] Include `next_review_at` (and `interval_days`) in `GET /words/due` response schema so due-word clients have real scheduling metadata.
- [x] Remove the unused `db: Depends(get_db)` dependency from `/ws/notifications` so idle WebSockets do not hold Postgres pool connections open indefinitely and exhaust the pool.
- [x] Fix WebSocket lifecycle & concurrency: verify user still exists at connect time, close active WebSockets on user deletion (`delete_user`), and iterate a snapshot copy of `active_connections[user_id]` in `ConnectionManager.push_notification()` so concurrent disconnects cannot skip sockets.
- [x] Fix the WebSocket heartbeat: use a non-blocking receive with a timeout (or a separate ping task) so idle clients are actually pinged and silent connections are detected; verify with a component test.
- [x] Add `proxy_read_timeout` to the nginx `/ws` location so idle WebSocket connections aren't killed at the default 60s.
- [x] Fix the worker ack/requeue path so "requeue" actually requeues (the callback's return value must drive ack/nack, not the `message.process()` context exit) — builds on 6.3.
- [x] Make RabbitMQ publish failures visible (log a warning, and surface the undelivered job) instead of silently skipping when disconnected.
- [x] Add a reconcile sweep for orphaned `pending` jobs (older than a threshold) that re-publishes or fails them.
- [x] Add periodic cleanup: call `delete_expired_refresh_tokens` and delete succeeded jobs so the `jobs` and `refresh_tokens` tables don't grow unbounded (a scheduled/periodic task runner).
- [x] Replace the `print()` stubs in `app/service/notification.py` with a real SMTP/transactional email client, templates, and failure semantics behind the job pipeline.
- [x] Add pagination to `GET /words/due` (and any other unbounded list endpoints) so a heavy user can't trigger an oversized response.
- [x] Harden the search/due queries: escape `%`, `_`, and `\` wildcards in word search, replace leading-wildcard `ilike` search with a Postgres trigram or `tsvector` index (or another index that fits the query), and add a composite index on `words(user_id, next_review_at)` for the due-words query.
- [x] Fix `alembic/env.py` `run_migrations_offline()` to resolve `DATABASE_URL` from settings/env instead of `alembic.ini`'s SQLite URL.
- [x] Close the request-size bypass: enforce the body-size limit for chunked transfer-encoding too (currently only `content-length` is checked).

### 7.3 Security

- [x] Run the API container as a non-root `USER` in the Dockerfile (with a builder stage).
- [x] Add startup validation that rejects a missing, too-short, or placeholder `SECRET_KEY` (and health/metrics secrets) — at minimum in production.
- [x] Remove `nginx/certs/devflow.key`/`.crt` from git; regenerate locally (openssl/mkcert) and gitignore them if local HTTPS is wanted.
- [x] Fix Grafana anonymous admin: disable anonymous access (or set role to Viewer) and change the default admin password.
- [x] Add security headers (`X-Content-Type-Options`, `X-Frame-Options`/CSP frame-ancestors, `Referrer-Policy`, and a CSP where feasible) in nginx or middleware.
- [x] Rate-limit and cap WebSocket connections (per-user connection cap in `ConnectionManager`; connect-time limit).
- [x] Validate/truncate the client-supplied `x-request-id` (or always generate it server-side) to prevent log bloat/injection.
- [x] Move the WebSocket auth token out of the query string (e.g., `Sec-WebSocket-Protocol` or first-message auth) so tokens don't land in nginx/uvicorn access logs.
- [x] Re-evaluate token storage: compare `localStorage` vs httpOnly cookie (with CSRF handling) for access/refresh tokens; document the decision and threat assumptions.
- [x] Use `secrets.compare_digest` instead of `!=` in `verify_health_token` and `verify_metrics_token`.
- [x] Catch `KeyError` and `ValueError` in `decode_access_token` (`app/security/jwt.py`) so malformed payloads (missing/non-int `sub`) return `None` (401) instead of 500.
- [x] Disable `/docs`, `/redoc`, and `/openapi.json` when `environment == "production"`, and remove public `/metrics`, `/docs`, and `/openapi.json` proxy blocks from `nginx/nginx.conf`.
- [x] Stop hardcoding the Prometheus `bearer_token` in `prometheus.yml`; inject it from the environment, and make CI verify Prometheus actually scrapes `/metrics` (not just that `/metrics` returns a status).

### 7.4 Observability

- [x] Ensure 5xx responses are recorded in the request metrics (currently exceptions raised inside routes bypass the metrics middleware).
- [x] Collapse unmatched/404 route labels in the metrics middleware to a single bucket to prevent Prometheus label cardinality blowup.
- [x] Add tracing (OpenTelemetry) across API → database → worker/RabbitMQ so requests can be correlated end-to-end.
- [x] Add log aggregation (Loki + Promtail, fitting the existing Grafana) so logs survive container restarts.
- [x] Add Alertmanager + alert rules (pairs with the deferred 3.7 alerting thresholds).
- [x] Add frontend error monitoring (@sentry/react) so client-side failures are visible. *(Completed in Phase 8.1 — gated by `VITE_SENTRY_DSN`, with `ErrorBoundary` and Nginx CSP `connect-src`)*
- [x] Ensure structured log `extra={...}` fields reach the JSON output (metadata contract — deferred 2.3 item).

### 7.5 CI, tooling, and API hygiene

- [x] Add type checking (mypy) with a strictness baseline; run it in CI and pre-commit.
- [x] Add `ruff format --check` and coverage (`pytest-cov`) with a threshold to CI.
- [x] Fix broken/missing tests: add the missing `assert resp.status_code == 401` in `tests/review/test_review_words.py:test_review_without_token_returns_401` (and remove duplicate assert), add real `/ws/notifications` WebSocket integration tests in `tests/notification/test_websocket.py`, and fix `_FakeRedisSortedSet` in `tests/conftest.py` (`{member: score}` instead of `{score: member}`).
- [x] Make `test-docker-smoke` `curl` checks (`/` and `/metrics` 200/404) assert expected status codes and fail on mismatch instead of printing status codes and exiting 0.
- [x] Add secret scanning (gitleaks/trufflehog) and dependency vulnerability scanning (uv audit / pip-audit) to CI.
- [x] Add frontend lint (ESLint) + format (Prettier) + `npm audit`; make the CI frontend checks fail on errors rather than printing status codes. *(Completed in Phase 8.1)*
- [x] Add frontend component/unit tests (Vitest + React Testing Library) for the auth/word/review flows. *(Completed in Phase 8.4)*
- [x] Generate TypeScript types from the OpenAPI schema (openapi-typescript/orval) so backend schema changes become compile-time frontend errors. *(Completed in Phase 8.1 — `scripts/export_openapi.py` + `openapi-typescript` + CI drift check)*
- [x] Add property-based testing (`hypothesis`) for the review scheduler.
- [x] Add `.dockerignore` files (root + frontend) and a builder-stage backend image so host `node_modules`/`.env`/`.git` never enter images; add a Dockerfile `HEALTHCHECK`.
- [x] Make frontend runtime configuration explicit (build args or runtime env) so `VITE_API_BASE`/`VITE_WS_URL` aren't baked from a local `.env` at build time. *(Completed in Phase 8.1 — runtime `/env-config.js` via `frontend/40-env-config.sh`)*
- [x] Move dev-only tools (e.g., `ruff`) out of production dependencies into the dev group.
- [x] Migrate the frontend to TypeScript (phased) for typed responses, tokens, and notifications (completed in Phase 8). *(Completed in Phase 8.1)*
- [x] Decide and apply API versioning/prefix (`/api/v1`) before public use, and separate backend proxy routes from React SPA routes in `nginx/nginx.conf` + `frontend/Dockerfile` (`COPY nginx.conf`) so browser reloads on `/words`, `/words/:id/*`, and `/admin` hit the SPA instead of FastAPI. *(`/api/v1` + `nginx/nginx.conf` `/api/` proxy split applied; `frontend/Dockerfile` `COPY nginx.conf` finishes in Phase 8.1)*

### 7.6 Documentation and repository hygiene

- [x] Write a real `README.md`: prerequisites, setup, run, migrate, test, and the Compose services (including the new PostgreSQL GUI).
- [x] Version the `docs/roadmaps/` phase documents (remove the gitignore entry) so phase history is tracked. *(removed unnecessary local `docs/roadmaps/` directory and `/docs/roadmaps/` gitignore rule)*
- [x] Remove the 261KB `New Text Document.txt` from `.github/workflows`.
- [x] Fix `seed_admin.ps1` (`Copy-Path` is not a PowerShell cmdlet; use `Copy-Item`).
- [x] Document the custom PyPI mirror in `pyproject.toml` and its availability requirement (or move to the default index).
- [x] Remove the dead `env_file: .env` from the `prometheus` Compose service. *(removed `env_file: .env`; scoped `METRICS_SECRET` explicitly under `environment`)*

**Exit criteria:** The app runs on a single database engine (PostgreSQL) with a GUI for local inspection; the known correctness, security, and observability gaps are closed with test evidence; and CI enforces lint, types, coverage, security, and frontend quality before merge.

---

## Phase 8: Frontend Rebuild & Redesign

Replace the Phase 4 prototype with a clean, maintainable, type-safe frontend built against the hardened Phase 7 `/api/v1` contract and auth architecture.

### 8.1 Frontend foundation, typing, and proxy routing

- [x] Rebuild the frontend in TypeScript with a consistent styling system (e.g., Tailwind CSS, replacing ad-hoc inline styles) and clean route/component structure.
- [x] Enforce ESLint + Prettier and wire generated OpenAPI types (`openapi-typescript` / `orval`) into all API calls and component props so backend schema changes fail at compile time.
- [x] Add frontend error monitoring (@sentry/react + ErrorBoundary + Nginx CSP connect-src) gated by VITE_SENTRY_DSN (deferred from Phase 7.4).
- [x] Fix Nginx + Docker SPA serving: copy `frontend/nginx.conf` (with `try_files $uri $uri/ /index.html`) in `frontend/Dockerfile`, remove dead `/api` blocks if unused, and ensure `nginx/nginx.conf` routes `/api/*` + `/ws` to FastAPI and all SPA routes (`/words`, `/words/:id/*`, `/review`, `/profile`, `/admin`) to the frontend.
- [x] Derive the WebSocket URL dynamically (`ws://` or `wss://` from `window.location.host` unless overridden via runtime config) instead of hardcoding `ws://localhost:8000`.

### 8.2 Centralized API client, auth state, and WebSocket sync

- [x] Build a single `apiRequest()` client that always verifies `res.ok` before parsing responses and normalizes all FastAPI error payloads (including 422 validation arrays) so UI components never render raw error objects or crash React.
- [x] Synchronize `AuthContext` state with silent token refresh (`tryRefresh()`), profile updates (`updateUser()`), and password changes (clear/re-auth revoked refresh tokens cleanly without stale UI or full-page reload hacks).
- [x] Reconnect the notification WebSocket with the latest access token after refresh, and make `NotificationBell` toggleable/dismissible with explicit open/close state.

### 8.3 Redesigned learning workflows and UX

- [x] Redesign Auth flows (Login, Signup) with clear field validation and accessible error/loading states.
- [x] Redesign Vocabulary management (list, search, pagination, create, edit, review history): make `example_sentence` properly optional (no bogus `required` attribute or `null` controlled-input warnings) and fix search/pagination state transitions.
- [x] Redesign the Spaced-Repetition Review flow (flashcard/reveal UX): safely format `next_review_at` (no `"Invalid Date"` or `1970-01-01` fallback on `null`), omit empty quotes when `example_sentence` is `null`, and support paginated due-word batches.
- [x] Redesign Profile (including clearing optional `phone: null` and instant `Navbar` username sync) and Admin user management views.

### 8.4 Frontend testing and CI verification

- [x] Add Vitest + React Testing Library tests covering auth refresh, word CRUD + 422 error rendering, optional fields, review flow, profile updates, and `NotificationBell` toggle/dismiss behavior.
- [x] Add end-to-end browser tests (e.g., Playwright) running through the Nginx gateway to verify full user journeys, direct navigation/F5 reloads on `/words` and `/admin`, and real-time WebSocket notifications in CI.

**Exit criteria:** The frontend builds with zero TypeScript/ESLint errors, survives browser reloads behind Nginx on all routes, stays synchronized across token refresh and WebSockets, and passes unit, component, and browser E2E checks in CI.

---

## Phase 9: AI-assisted word learning

> **Continued in `WordFlow`:** Phases 9–12 (domain-specific AI tutoring, speech, and assessments) are kept here for historical context from `v0.13.0` and continue in the sibling `WordFlow` repository.

Add AI as an extension of the existing vocabulary feature. Prefer a minimal vertical slice first; use the architecture and job-processing concepts already learned where the use case benefits from them.

### 9.1 AI integration

- [ ] Select one AI provider and implement a minimal working integration.
- [ ] Store its API key in environment configuration.
- [ ] Keep external provider calls out of API route handlers.
- [ ] Create a focused AI service with typed inputs and outputs.
- [ ] Configure request timeouts and handle provider failures.
- [ ] Mock the AI provider in automated tests.
- [ ] Define safe handling of provider data, sensitive information, cost/usage limits, and logging.
- [ ] Decide which calls should be synchronous and which, if any, should become background jobs based on latency, retries, and user experience.

### 9.2 Word assistance

- [ ] Generate example sentences for a saved word.
- [ ] Explain word meanings at an appropriate learner level.
- [ ] Provide synonyms and usage distinctions.
- [ ] Offer additional examples on request.
- [ ] Validate that requests refer to words the current user may access.
- [ ] Store generated results only when persistence provides a clear benefit.

### 9.3 Ask questions about a word

- [ ] Add a question-and-answer endpoint scoped to a word.
- [ ] Supply relevant word information as context to the AI.
- [ ] Return the answer in a predictable response schema.
- [ ] Add tests for provider errors and invalid requests.
- [ ] Record basic AI request status, latency, and usage information.

**Engineering concepts:** External API integration, provider boundaries, timeouts, failure handling, structured outputs, mocking, observability, responsible usage limits, and the choice between request-response and asynchronous processing.

**Exit criteria:** A learner can request useful AI assistance for a word without disrupting normal vocabulary features when the AI provider is unavailable.

---

## Phase 10: Text-based AI tutor

Expand from single-word questions into persistent learning conversations.

### 10.1 Conversation persistence

- [ ] Create `Conversation` and `Message` models.
- [ ] Define relationships between users, conversations, and messages.
- [ ] Add migrations and database constraints.
- [ ] Implement conversation creation and listing.
- [ ] Implement message retrieval with pagination.
- [ ] Ensure users can access only their own conversations.
- [ ] Add tests for ownership, ordering, and persistence.

### 10.2 Text tutor

- [ ] Add an endpoint to send a message to a conversation.
- [ ] Persist user messages and assistant responses.
- [ ] Handle provider failures without corrupting conversation history.
- [ ] Support grammar explanations and corrections.
- [ ] Add writing-practice mode.
- [ ] Add guided English conversation mode.
- [ ] Support feedback settings, such as immediate correction versus feedback after a response.
- [ ] Pass relevant learner and conversation context to the AI.

### 10.3 Longer conversations and streaming

- [ ] Control how much conversation history is sent to the model.
- [ ] Learn when to summarize older conversation messages.
- [ ] Add streaming responses using Server-Sent Events (SSE).
- [ ] Handle client disconnections and incomplete responses.
- [ ] Test streaming behavior and provider failures.
- [ ] Introduce prompt and response evaluations to detect regressions.

**Exit criteria:** Learners can hold persistent conversations with the tutor, receive useful writing and grammar feedback, and use streaming without compromising message history.

---

## Phase 11: Speech and pronunciation

Implement this in separate, testable steps. Speech recognition, speech generation, pronunciation assessment, and real-time conversation are different capabilities.

### 11.1 Speech recognition

- [ ] Accept short audio recordings.
- [ ] Validate file types, duration, and size.
- [ ] Integrate a speech-to-text provider.
- [ ] Return a transcript and provider status.
- [ ] Handle unsupported audio and provider errors.
- [ ] Define whether audio is retained and when it is deleted.

### 11.2 Spoken learning practice

- [ ] Feed transcripts into existing grammar-feedback logic.
- [ ] Compare a transcript against a target sentence where applicable.
- [ ] Add text-to-speech for words, examples, and tutor responses.
- [ ] Keep speech provider integration separate from tutoring logic.
- [ ] Test audio-processing failures and transcription edge cases.

### 11.3 Pronunciation feedback

- [ ] Integrate a provider that explicitly supports pronunciation assessment.
- [ ] Return pronunciation results separately from grammar feedback.
- [ ] Explain uncertainty instead of presenting inaccurate scores as facts.
- [ ] Evaluate results against a set of representative test recordings.

### 11.4 Longer-running audio processing — Optional, advanced

- [ ] Use the Phase 6 job/worker architecture if audio processing is too long or failure-prone for a normal request.
- [ ] Track job states, retries, safe duplicate handling, and recovery.
- [ ] Store larger audio objects in object storage when needed.

### 11.5 Real-time voice tutor — Optional, advanced

- [ ] Design a voice-session lifecycle.
- [ ] Learn WebSockets or an appropriate real-time streaming transport.
- [ ] Coordinate incoming audio, transcription, AI responses, and audio playback.
- [ ] Handle interruptions, disconnects, and expired sessions.
- [ ] Measure response latency and reliability.

**Exit criteria:** Learners can practise speaking, receive transcripts and feedback, hear generated speech, and (if 11.5 is pursued) hold voice conversations.

---

## Phase 12: Review sessions and assessments

Extend the existing learning records instead of building a disconnected exam system. Use review-history data from Phase 3.

### 12.1 Review dashboard

- [ ] Show vocabulary due for review.
- [ ] Show review history and accuracy (using `WordReview` table from Phase 3).
- [ ] Identify words that are repeatedly answered incorrectly.
- [ ] Recommend what to review next.
- [ ] Evaluate Redis read caching for dashboard/due-word stats only after measuring query latency (user-scoped cache keys, short TTL + explicit write invalidation, and PostgreSQL fallback on Redis failure).

### 12.2 Quiz sessions

- [ ] Define reusable exercise types and grading rules.
- [ ] Implement vocabulary recall and multiple-choice questions.
- [ ] Create quiz sessions with persisted attempts and answers.
- [ ] Calculate scores using deterministic rules wherever possible.
- [ ] Show results and explanations after completion.
- [ ] Add tests for scoring and incomplete attempts.

### 12.3 Broader assessments — Optional, advanced

- [ ] Add fill-in-the-blank and sentence-construction exercises.
- [ ] Add grammar-focused question sets.
- [ ] Add timed exams and randomized question selection.
- [ ] Add writing assessment with a defined rubric.
- [ ] Integrate speaking assessment with the Phase 11 speech features.
- [ ] Store assessment results so learner progress can be compared over time.

**Exit criteria:** The app can measure vocabulary and grammar performance, track completed assessments, and direct learners toward areas that need improvement.

---

## Phase 13: Account identity, verification, and recovery

Add verified identities, third-party login, and password recovery before splitting the reusable starter template from the domain app. Build on the transactional-email delivery and job pipeline from Phase 7 and keep token handling aligned with `docs/ADR-token-storage.md`.

### 13.1 Email verification & change-email verification

- [x] Add `email_verified` (`Boolean`, default `False`, `server_default=false`) to `User` with an Alembic migration (mark existing/seeded/OAuth users verified as appropriate).
- [x] Switch `POST /api/v1/auth/signup` to a 2-step OTP flow (code-before-user creation): validate inputs and uniqueness, store hashed signup payload + hashed 6-digit OTP + attempt count + resend cooldown in Redis, and queue a transactional verification email job via RabbitMQ/worker without inserting into `users` yet.
- [x] Add `POST /api/v1/auth/signup/verify` (verify OTP atomically, create `User(email_verified=True)`, clear pending state, and issue `TokenResponse`) and `POST /api/v1/auth/signup/resend` (rate-limited + cooldown).
- [x] Make Docker Compose `worker` SMTP env vars overridable from `.env` (`${SMTP_HOST:-mailpit}`, `${SMTP_PORT:-1025}`, `${SMTP_USE_TLS:-false}`, `${SMTP_USE_SSL:-false}`) so `.env` switches cleanly between Mailpit (default) and real SMTP (e.g. Gmail App Password).
- [x] Add verify-before-change-email flow in Profile (`POST /api/v1/users/me/email/send-otp` and `POST /api/v1/users/me/email/verify`) that emails a 6-digit code to the new address and updates `user.email` only after verification.
- [x] Update existing signup test fixtures/helpers and add tests for expiry, invalid/reused OTPs, max-attempt lockout, resend cooldowns, duplicate email/username handling, and change-email verification.

### 13.2 Phone / SMS OTP verification (optional in Profile)

- [x] Add `phone_verified` (`Boolean`, default `False`, `server_default=false`) to `User` with an Alembic migration; automatically reset `phone_verified = False` whenever `phone` changes via `PATCH /api/v1/users/me`.
- [x] Implement an `SmsProvider` boundary (`app/service/sms.py`) switchable via `SMS_PROVIDER` in `.env`:
  - `mailpit` (default, free dev mode): delivers the 6-digit OTP to the user's email in Mailpit (and logs in dev).
  - `melipayamak`: REST/Pattern (`bodyId`) adapter configured via `.env` (`MELIPAYAMAK_*`).
- [x] Add `POST /api/v1/users/me/phone/send-otp` and `POST /api/v1/users/me/phone/verify` backed by hashed OTPs in Redis (expiry, max attempts, reuse prevention, resend cooldown, and per-user/per-phone rate limiting).
- [x] Add tests for dev/mocked provider delivery, expiry, attempt limits, cooldowns, `phone` uniqueness collisions, and `phone_verified` reset on phone edits.

### 13.3 Google / OAuth login (`authlib`)

- [x] Compare rolling OAuth2/OIDC by hand vs `authlib` and record the trade-offs in `docs/ENGINEERING_DISCOVERY.md`.
- [x] Add `OAuthAccount` model (`id`, `user_id` FK with cascade, `provider`, `provider_subject`, unique constraint on `(provider, provider_subject)`) and make `User.password_hash` nullable for passwordless OAuth signups (Alembic migration). Never store provider access/refresh tokens.
- [x] Implement backend-driven OIDC with `authlib`: `GET /api/v1/auth/google/login` → `GET /api/v1/auth/google/callback` → validate Google ID token (`email_verified == true`), find or create `User` (auto-generating a unique `username` if new; safely auto-linking when an existing local account has a verified email and rejecting unsafe collisions), store a 60s single-use exchange code in Redis, redirect to SPA `/auth/callback?code=...`, and exchange via `POST /api/v1/auth/google/exchange` for `TokenResponse` (keeping JWTs out of URLs/logs per `docs/ADR-token-storage.md`).
- [x] Allow OAuth-only (`password_hash is None`) users to set an initial local password safely in Profile (`PATCH /api/v1/users/me`).
- [x] Add tests for OAuth callback validation, new-user creation + username collision handling, safe account linking, rejecting unverified email claims, one-time exchange-code reuse/expiry, and setting a local password.

### 13.4 Forgot / Reset password

- [x] Add `POST /api/v1/auth/password/forgot` returning a uniform generic `200` response (anti-enumeration), storing a hashed 6-digit reset OTP in Redis (TTL, max attempts, resend cooldown) and queuing `"send_password_reset_email"` via RabbitMQ/worker.
- [x] Add `POST /api/v1/auth/password/reset` verifying email + OTP, updating `password_hash` (also enabling password setup/reset cleanly), and revoking all existing refresh tokens + disconnecting active WebSocket sessions for that user.
- [x] Add tests for unknown-email anti-enumeration, expired/invalid/reused codes, max attempts, and refresh-token/WebSocket revocation after reset.

### 13.5 Frontend UI & end-to-end tests

- [x] Update React auth pages: 2-step Signup OTP form with resend countdown, `"Forgot password?"` + reset password form on Login, and `"Continue with Google"` button + `/auth/callback` exchange handler.
- [x] Update React Profile/Settings page: `Verified` badges for email/phone, Change Email OTP modal, optional Phone SMS OTP verification modal, and `"Set password"` flow for Google-only accounts.
- [x] Regenerate frontend OpenAPI TypeScript types (`scripts/export_openapi.py`), update Playwright E2E auth helpers, and add Vitest + Playwright coverage for Phase 13 flows.

**Exit criteria:** Users must verify their email via 6-digit OTP to complete signup, can verify a changed email or optional phone number via Mailpit/Melipayamak, can reset forgotten passwords with full session revocation, and can sign in safely with Google OAuth without exposing JWTs in URLs.
---

## Phase 14: Final deployment and release operations

Operational concepts should already have been explored locally in Phase 3. This phase applies and verifies them in the actual deployment environment. Deployment is deliberately late in the learning sequence, but not the first time backups, observability, or recovery are practised.

### 14.1 Choose and document the target

- [ ] Compare appropriate server/hosting options and identify cost, access, persistence, network, and operational constraints.
- [ ] Define required services, ports, DNS/TLS, secrets, persistent storage, and resource limits.
- [ ] Document the intended architecture and recovery expectations.

### 14.2 Release pipeline and deployment

- [ ] Extend CI with the appropriate production-image build and checks.
- [ ] Decide whether deployment should be automatic or require an explicit release action.
- [ ] Deploy the API, frontend, PostgreSQL, reverse proxy, and required worker/queue components using the selected topology.
- [ ] Configure production secrets outside images and source control.
- [ ] Apply migrations safely and document rollback/recovery limitations.
- [ ] Configure health checks, restart behavior, TLS, trusted proxy headers, and request-size/rate limits for the actual topology.
- [ ] Mark the existing Phase 2.2 deployment checkbox complete only after the real deployment has been tested.

### 14.3 Verify operation and recovery

- [ ] Verify that logs, request IDs, error monitoring, and relevant metrics work in the deployed environment.
- [ ] Verify backups are being created and are recoverable from the actual backup location.
- [ ] Perform a documented restore/recovery exercise appropriate to the deployment target.
- [ ] Verify behavior during application restart, database unavailability, worker failure, and external-provider failure where applicable.
- [ ] Document known limitations, operational procedures, and steps to take when the service is unhealthy.
- [ ] Verify that secrets, personal data, tokens, and sensitive AI inputs are not unnecessarily exposed in logs or monitoring.

**Exit criteria:** The deployed system can be set up/released repeatably, monitored, and recovered using documented procedures. This phase applies skills learned earlier rather than introducing all operational practices for the first time.

---
## Cross-cutting engineering discovery checklist

Revisit these concepts as relevant to each phase. This list is a discovery map, not a requirement to implement every technology.

- **Architecture:** layered architecture, modular monoliths, domain boundaries, dependency direction, interfaces, coupling, cohesion, and service extraction.
- **API design:** validation, error contracts, pagination, idempotency, versioning, compatibility, and documentation.
- **Authentication and authorization:** token/session lifecycles, refresh and revocation, roles/permissions, password reset, secret management, and browser security.
- **Data and transactions:** migrations, constraints, isolation levels, atomic updates, concurrency, indexing, query plans, connection pools, and recovery.
- **Distributed systems:** process-local versus shared state, queues, brokers, workers, delivery semantics, retries, idempotency, backpressure, and partial failures.
- **Performance:** measurement before optimization, caching, limits, load testing, and database/application bottlenecks.
- **Reliability and operations:** logs, metrics, traces, error monitoring, health checks, timeouts, graceful shutdown, backups, restore tests, and incident recovery.
- **Testing:** unit/integration/contract tests, test isolation, production-database testing, failure injection, concurrency tests, and end-to-end UI tests.
- **Infrastructure and delivery:** Docker, Compose, reverse proxies, HTTPS, trusted headers, CI/CD, migrations in releases, configuration, and rollback plans.
- **AI and external integrations:** provider boundaries, timeout/cost controls, structured outputs, privacy, evaluations, and failure isolation.

## Working rules

- Do not start a phase merely because its predecessor has a heading marked complete; verify the relevant exit criteria.
- Within a phase, implement one small slice at a time.
- For a feature or design decision, first discover meaningful approaches, compare trade-offs, and explain unfamiliar concepts that are relevant to the decision.
- Do not turn every discovery into implementation. Decide whether to implement it, test it as an educational experiment, or defer it.
- Preserve completed historical checkboxes. Track improvements in new upgrade checkpoints rather than rewriting completed work to imply it was always more mature than it was.
- Do not remove an existing planned section or feature without explaining the reason and getting my approval.
- Do not introduce a queue, cache, microservice, or abstraction without understanding the problem it solves and the alternatives.
- Revisit the roadmap when a design decision materially changes, and commit roadmap changes with the related implementation.
