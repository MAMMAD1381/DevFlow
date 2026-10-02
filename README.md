# DevFlow

Exam-focused English learning platform.

The review queue is generated from a learner's **own mistakes** rather than
from a fixed syllabus. Text-first by design: the learning engine is a pure
domain layer, and the AI tutor is a swappable implementation behind a single
interface.

**Status: Phase 0.** Authentication is complete and tested; the learning
domain (courses, lessons, cards, spaced repetition) is not built yet.

---

## Stack

| | |
|---|---|
| Language | Python 3.14 |
| API | FastAPI |
| ORM | SQLAlchemy 2.0 (async) |
| Migrations | Alembic (async env) |
| Validation | Pydantic v2 + pydantic-settings |
| Auth | Argon2 + JWT (PyJWT) |
| Database | SQLite (dev) / PostgreSQL (prod) |
| Tooling | uv, ruff, mypy, pytest, Docker, GitHub Actions |

## Architecture

```
app/
├── api/v1/          HTTP layer: routes only, no business logic
├── core/            settings, logging, custom column types
├── crud/            data access; flushes, never commits
├── services/        business logic; owns transaction boundaries
├── models/          SQLAlchemy ORM
├── schemas/         Pydantic request/response models
├── security/        password hashing, JWT, auth dependencies
├── exceptions/      domain errors carrying HTTP status + error code
├── middleware.py    request ids, HTTPS redirect
├── database.py      engine, session factory, get_db dependency
└── main.py          app wiring, lifespan, error envelope
```

Two rules keep this honest:

1. **Routes never commit.** Services own transactions, so a multi-step
   operation is atomic or it does not happen.
2. **Errors are typed.** Every expected failure is an `AppError` subclass
   carrying a status code and a machine-readable code, rendered by one
   handler into one consistent envelope.

## Getting started

```bash
uv sync --all-groups          # install
cp .env.example .env          # then edit SECRET_KEY
uv run alembic upgrade head   # create the schema
uv run uvicorn app.main:app --reload
```

Docs at <http://127.0.0.1:8000/docs>.

Generate a signing key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`SECRET_KEY` must be at least 32 characters; the app refuses to boot
otherwise, because a guessable key invalidates every token it signs.

### With Docker

```bash
export SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(48))")
docker compose up --build
```

Brings up PostgreSQL, Redis, and the API. The container runs as a non-root
user and has a readiness probe that checks the database, not just the process.

## API

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/v1/auth/signup` | — | Register |
| `POST` | `/api/v1/auth/login` | — | Get token pair |
| `POST` | `/api/v1/auth/refresh` | — | Rotate refresh token |
| `POST` | `/api/v1/auth/logout` | — | Revoke one refresh token |
| `POST` | `/api/v1/auth/logout-all` | ✓ | Revoke every session |
| `GET` | `/api/v1/users/me` | ✓ | Current user |
| `PATCH` | `/api/v1/users/me` | ✓ | Partial update |
| `DELETE` | `/api/v1/users/me` | ✓ | Delete account |
| `GET` | `/api/v1/users/{id}` | — | Fetch by id |
| `GET` | `/api/v1/health` | — | Liveness |
| `GET` | `/api/v1/health/ready` | — | Readiness (checks DB) |

### Errors

Every failure returns the same shape, so clients can branch on `code`:

```json
{
  "error": {
    "code": "invalid_credentials",
    "message": "Invalid email or password.",
    "request_id": "9f2c1a4e7b3d4c5f8a1e2b3c4d5e6f70"
  }
}
```

The `request_id` matches the `X-Request-ID` response header and appears in the
server logs, so a user-reported error maps directly to a log line.

## Auth design

Access tokens are short-lived JWTs. Refresh tokens are stored **by `jti`, not
by token**, so a database dump does not yield usable credentials.

Every refresh rotates the token. Replaying an already-rotated token means the
token leaked, so the server revokes **every** session for that user — the
assumption is that a legitimate client never reuses a token.

Other decisions worth knowing:

- `sub` is a string, per RFC 7519. PyJWT ≥2.10 rejects an integer outright.
- Login against an unknown email still performs a hash comparison, so response
  time does not reveal which addresses are registered.
- `UTCDateTime` normalizes to UTC on write and re-attaches it on read, because
  SQLite returns naive datetimes even for `timezone=True` columns.

## Testing

```bash
uv run pytest                      # 43 tests
uv run pytest --cov=app            # with coverage
uv run pytest -m "not integration" # unit tests only
```

Tests run against an in-memory SQLite database with `get_db` overridden, so no
server and no network are involved. `conftest.py` provides `client`,
`auth_headers`, `user`, and `user_factory` fixtures.

CI runs the suite three ways: SQLite by default, and a dedicated PostgreSQL job
that runs `alembic upgrade head` then `alembic check`, so a migration
committed without being generated fails the build.

## Quality gates

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run pytest
```

All four run in CI and in `.pre-commit-config.yaml`.

## Roadmap

- [x] **Phase 0** — auth, migrations, tests, CI, Docker
- [ ] **Phase 1** — learning engine: courses, lessons, cards, SM-2 scheduler
- [ ] **Phase 2** — analytics over an append-only review-event stream
- [ ] **Phase 3** — job queue, scheduled jobs, Redis, observability
- [ ] **Phase 4** — frontend
- [ ] **Phase 5** — `LlmTutor` behind the `Tutor` protocol, eval harness, voice