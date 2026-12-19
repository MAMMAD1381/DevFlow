"""Seed an isolated Phase D benchmark dataset via Nginx and save bench_data.json."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
from pathlib import Path

import httpx

BASE_URL = "http://127.0.0.1"
OUT_PATH = Path(__file__).with_name("bench_data.json")
PASSWORD = "BenchPassword123!"

VOCAB_BANK = [
    (
        "resilience",
        "capacity to recover quickly from difficulties",
        "Resilience keeps systems online.",
    ),
    (
        "ephemeral",
        "lasting for a very short time",
        "Containers are ephemeral by design.",
    ),
    (
        "latency",
        "delay before a transfer of data begins",
        "Tail latency matters at p99.",
    ),
    (
        "concurrency",
        "ability to handle multiple tasks overlapping in time",
        "Async I/O boosts concurrency.",
    ),
    (
        "ubiquitous",
        "present, appearing, or found everywhere",
        "JSON APIs are ubiquitous.",
    ),
    (
        "throughput",
        "rate at which items are processed",
        "Measure throughput across VU steps.",
    ),
    (
        "amortize",
        "spread cost or effort gradually over time",
        "Hashing cost cannot be amortized.",
    ),
    (
        "idempotent",
        "producing the same result if applied multiple times",
        "Retries need idempotent handlers.",
    ),
    (
        "backpressure",
        "resistance opposing excessive incoming work",
        "Queues apply backpressure cleanly.",
    ),
    (
        "saturation",
        "point where a resource reaches maximum capacity",
        "Argon2 hits CPU saturation early.",
    ),
]


def _check_runtime_mode() -> dict[str, object]:
    snippet = (
        "import json; from app.config import settings; "
        "print(json.dumps({'rate_limit_enabled': settings.rate_limit_enabled, "
        "'sentry_enabled': bool(settings.sentry_dsn), "
        "'db_pool_size': settings.db_pool_size, "
        "'db_max_overflow': settings.db_max_overflow}))"
    )
    res = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "app",
            "/app/.venv/bin/python",
            "-c",
            snippet,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(res.stdout.strip().splitlines()[-1])


def _ensure_bench_users_exist(count: int) -> None:
    snippet = r"""
import asyncio, sys
from sqlalchemy import select
from app.database import SessionLocal
from app.models.user import User
from app.security.password import hash_password

async def main(n: int, password: str) -> None:
    pw_hash = hash_password(password)
    async with SessionLocal() as db:
        existing = set(
            (await db.execute(select(User.email).where(User.email.like("bench_%@example.com"))))
            .scalars()
            .all()
        )
        for idx in range(n):
            email = f"bench_{idx:03d}@example.com"
            if email in existing:
                continue
            db.add(
                User(
                    username=f"bench_{idx:03d}",
                    role="user",
                    email=email,
                    email_verified=True,
                    phone=None,
                    password_hash=pw_hash,
                )
            )
        await db.commit()

asyncio.run(main(int(sys.argv[1]), sys.argv[2]))
"""
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "app",
            "/app/.venv/bin/python",
            "-c",
            snippet,
            str(count),
            PASSWORD,
        ],
        check=True,
    )


async def _seed_user(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    idx: int,
    words_per_user: int,
) -> dict[str, object]:
    email = f"bench_{idx:03d}@example.com"
    username = f"bench_{idx:03d}"
    async with sem:
        r = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": PASSWORD},
        )
        r.raise_for_status()
        auth_data = r.json()
        token = auth_data["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        existing = await client.get(
            "/api/v1/words", params={"limit": 100, "offset": 0}, headers=headers
        )
        existing.raise_for_status()
        word_ids = [item["id"] for item in existing.json()["items"]]

        while len(word_ids) < words_per_user:
            w_idx = len(word_ids)
            base_word, meaning, example = VOCAB_BANK[w_idx % len(VOCAB_BANK)]
            wr = await client.post(
                "/api/v1/words",
                headers=headers,
                json={
                    "word": f"{base_word}-{idx:03d}-{w_idx:02d}",
                    "meaning": meaning,
                    "example_sentence": example,
                },
            )
            wr.raise_for_status()
            word_ids.append(wr.json()["id"])

        # Review the first 5 words so /words/due returns a realistic subset
        for wid in word_ids[: min(5, len(word_ids))]:
            rr = await client.post(
                f"/api/v1/words/{wid}/review",
                headers=headers,
                json={"rating": "good"},
            )
            rr.raise_for_status()

        return {
            "user_id": auth_data["user"]["id"],
            "email": email,
            "username": username,
            "password": PASSWORD,
            "access_token": token,
            "word_ids": word_ids,
        }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--users", type=int, default=50)
    parser.add_argument("--words-per-user", type=int, default=20)
    parser.add_argument("--allow-rate-limit", action="store_true")
    args = parser.parse_args()

    flags = _check_runtime_mode()
    print(f"[INFO] Runtime flags: {flags}")
    if flags["sentry_enabled"]:
        raise SystemExit(
            "[ABORT] SENTRY_DSN is enabled! Switch to Validation/Fuzz Mode first."
        )
    if flags["rate_limit_enabled"] and not args.allow_rate_limit:
        raise SystemExit(
            "[ABORT] RATE_LIMIT_ENABLED is True! Switch to Fuzz Mode (Rate Limit OFF) first."
        )

    _ensure_bench_users_exist(args.users)

    sem = asyncio.Semaphore(8)
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        (await client.get("/health/live")).raise_for_status()
        users = await asyncio.gather(
            *[
                _seed_user(client, sem, i, args.words_per_user)
                for i in range(args.users)
            ]
        )

    payload = {
        "search_terms": ["resil", "ephem", "laten", "concur", "ubiqu", "through"],
        "users": users,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    total_words = sum(len(u["word_ids"]) for u in users)
    print(f"[PASS] Seeded {len(users)} users and {total_words} words -> {OUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
