FROM python:3.14-slim

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Install libpq-dev for PostgreSQL client library (needed by psycopg/asyncpg)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy all project files so uv can resolve the local package
COPY pyproject.toml uv.lock README.md ./
COPY app ./app
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./

# Install production dependencies only (no dev/test dependencies)
RUN uv sync --frozen --no-cache --no-dev

# Expose the application port
EXPOSE 8000

# Run the application — apply DB migrations first, then start the server
# CMD ["sh", "-c", "uv run alembic upgrade head && uv run uvicorn app.main:app --host 0.0.0.0 --port 8000"]
CMD ["sh", "-c", "/app/.venv/bin/alembic upgrade head && /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000"]