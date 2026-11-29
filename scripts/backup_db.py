"""Database backup script using pg_dump.

Only PostgreSQL databases are supported (SQLite files can be copied directly
and are intentionally out of scope here). The script is gated behind the
``BACKUP_ENABLED`` setting so it never runs accidentally in production unless
explicitly opted in.

Usage:
    python scripts/backup_db.py
"""

from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from app.config import settings

BACKUP_FILE_PATTERN = "backup_{timestamp}.sql"


def _is_postgres(database_url: str) -> bool:
    return database_url.startswith("postgresql")


def _parse_postgres_url(database_url: str) -> dict[str, str | int]:
    parsed = urlparse(database_url)
    # Strip the async driver prefix: postgresql+asyncpg://... -> postgresql://...
    scheme = parsed.scheme.split("+")[0]
    return {
        "scheme": scheme,
        "host": parsed.hostname or "localhost",
        "port": parsed.port or 5432,
        "user": parsed.username or "postgres",
        "password": parsed.password or "",
        "dbname": parsed.path.lstrip("/") or "postgres",
    }


def _run_pg_dump(params: dict[str, str | int], output_path: Path) -> None:
    env = os.environ.copy()
    if params["password"]:
        env["PGPASSWORD"] = str(params["password"])

    cmd = [
        "pg_dump",
        "-h",
        str(params["host"]),
        "-p",
        str(params["port"]),
        "-U",
        str(params["user"]),
        "-d",
        str(params["dbname"]),
        "--no-owner",
        "--no-privileges",
        "-f",
        str(output_path),
    ]

    subprocess.run(cmd, env=env, check=True)


def _rotate_backups(backup_dir: Path, retention_count: int) -> None:
    """Keep only the most recent ``retention_count`` backup files."""
    if retention_count <= 0:
        return

    backups = sorted(
        (
            p
            for p in backup_dir.iterdir()
            if p.is_file() and p.name.startswith("backup_")
        ),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    for old in backups[retention_count:]:
        old.unlink()


def backup() -> Path | None:
    """Run a single pg_dump backup. Returns the backup path, or None if skipped."""
    if not settings.backup_enabled:
        return None

    if not _is_postgres(settings.database_url):
        print("Skipping backup: DATABASE_URL is not a PostgreSQL URL")
        return None

    backup_dir = Path(settings.backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    output_path = backup_dir / BACKUP_FILE_PATTERN.format(timestamp=timestamp)

    params = _parse_postgres_url(settings.database_url)
    _run_pg_dump(params, output_path)

    print(f"Backup written to {output_path}")

    _rotate_backups(backup_dir, settings.backup_retention_count)
    return output_path


if __name__ == "__main__":
    backup()
