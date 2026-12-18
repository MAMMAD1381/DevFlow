"""Local host-side DevFlow Control Panel (127.0.0.1-only).

Run from the repository root:
    uv run python scripts/control_panel.py
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse

REPO_ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = Path(__file__).with_name("control_panel.html")
BASE_COMPOSE = ["docker", "compose"]
VAL_COMPOSE = [
    "docker",
    "compose",
    "-f",
    "docker-compose.yml",
    "-f",
    "docker-compose.validation.yml",
    "--profile",
    "tracing",
]
PROF_ARGS = ["-f", "docker-compose.profiling.yml", "--profile", "profiling"]


def _compose_for(base_mode: str, pyroscope: bool = False) -> list[str]:
    base = BASE_COMPOSE if base_mode == "normal" else VAL_COMPOSE
    return [*base, *PROF_ARGS] if pyroscope else list(base)


ALL_SERVICES = (
    "app",
    "worker",
    "nginx",
    "frontend",
    "postgres",
    "redis",
    "rabbitmq",
    "prometheus",
    "postgres-exporter",
    "redis-exporter",
    "loki",
    "promtail",
    "grafana",
    "tempo",
    "pyroscope",
    "mailpit",
    "adminer",
)

SERVICE_LINKS = [
    {
        "id": "nginx",
        "name": "DevFlow App",
        "url": "http://127.0.0.1",
        "desc": "Public Nginx entrypoint (SPA + API)",
    },
    {
        "id": "grafana",
        "name": "Grafana",
        "url": "http://127.0.0.1:3000",
        "desc": "Dashboards & Loki log explorer",
    },
    {
        "id": "prometheus",
        "name": "Prometheus",
        "url": "http://127.0.0.1:9090",
        "desc": "Metrics & rule targets",
    },
    {
        "id": "tempo",
        "name": "Tempo (Traces)",
        "url": "http://127.0.0.1:3000/explore",
        "desc": "Distributed OpenTelemetry traces (Grafana)",
    },
    {
        "id": "pyroscope",
        "name": "Pyroscope (Profiles)",
        "url": "http://127.0.0.1:3000/explore",
        "desc": "Continuous Python CPU flamegraphs (Grafana)",
    },
    {
        "id": "mailpit",
        "name": "Mailpit",
        "url": "http://127.0.0.1:{mailpit_port}",
        "desc": "Captured transactional emails",
    },
    {
        "id": "rabbitmq",
        "name": "RabbitMQ",
        "url": "http://127.0.0.1:15672",
        "desc": "Broker queues & consumers",
    },
    {
        "id": "adminer",
        "name": "Adminer",
        "url": "http://127.0.0.1:{adminer_port}",
        "desc": "PostgreSQL web GUI (Server: postgres)",
    },
]

panel_app = FastAPI(title="DevFlow Local Control Panel", docs_url=None, redoc_url=None)

_job_lock = asyncio.Lock()
_current_job: dict[str, object] = {
    "job_id": None,
    "action": None,
    "status": "idle",
    "returncode": None,
    "started_at": None,
    "finished_at": None,
    "lines": [],
}
_job_state: dict[str, asyncio.Task[None] | None] = {"task": None}
_active_proc: dict[str, asyncio.subprocess.Process | None] = {"proc": None}


def _read_env_value(key: str, default: str = "") -> str:
    env_file = REPO_ROOT / ".env"
    if not env_file.exists():
        return default
    for raw_line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip().upper() == key.upper():
            val = v.split("#", 1)[0].strip().strip("'\"")
            return val or default
    return default


def _append_log(line: str) -> None:
    lines = _current_job["lines"]
    assert isinstance(lines, list)
    lines.append(line.rstrip("\r\n"))
    if len(lines) > 600:
        del lines[: len(lines) - 600]


async def _capture(
    cmd: list[str],
    *,
    timeout: float = 10.0,
) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(REPO_ROOT),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        with suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
        return 124, "", "command timed out"
    return (
        proc.returncode or 0,
        out_b.decode("utf-8", errors="replace"),
        err_b.decode("utf-8", errors="replace"),
    )


async def _run_step(
    cmd: list[str],
    *,
    env_overrides: dict[str, str] | None = None,
    unset_env: tuple[str, ...] = (),
    ignore_error: bool = False,
) -> int:
    _append_log(f"$ {' '.join(cmd)}")
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    for name in unset_env:
        env.pop(name, None)
    if env_overrides:
        env.update(env_overrides)

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    _active_proc["proc"] = proc
    try:
        assert proc.stdout is not None
        while True:
            raw = await proc.stdout.readline()
            if not raw:
                break
            _append_log(raw.decode("utf-8", errors="replace"))
        rc = await proc.wait()
    finally:
        _active_proc["proc"] = None
    if rc != 0 and not ignore_error:
        _append_log(f"[error] command exited with code {rc}")
    return rc


def _parse_compose_ps(raw: str) -> list[dict[str, object]]:
    text = raw.strip()
    if not text:
        return []
    if text.startswith("["):
        data = json.loads(text)
        return data if isinstance(data, list) else []
    items: list[dict[str, object]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            with suppress(json.JSONDecodeError):
                parsed = json.loads(stripped)
                if isinstance(parsed, dict):
                    items.append(parsed)
    return items


async def _get_runtime_flags(app_running: bool) -> dict[str, object] | None:
    if not app_running:
        return None
    snippet = (
        "import json; from app.config import settings; "
        "print(json.dumps({"
        "'environment': settings.environment, "
        "'rate_limit_enabled': settings.rate_limit_enabled, "
        "'sentry_enabled': bool(settings.sentry_dsn), "
        "'otel_endpoint': settings.otel_exporter_otlp_endpoint or '', "
        "'pyroscope_enabled': bool(settings.pyroscope_server_address)"
        "}))"
    )
    rc, out, _ = await _capture(
        [*BASE_COMPOSE, "exec", "-T", "app", "/app/.venv/bin/python", "-c", snippet],
        timeout=8.0,
    )
    if rc != 0:
        return None
    with suppress(json.JSONDecodeError):
        parsed = json.loads(out.strip().splitlines()[-1])
        if isinstance(parsed, dict):
            return parsed
    return None


async def _detect_compose_mode() -> tuple[list[str], dict[str, str], tuple[str, ...]]:
    """Return compose command, env overrides, and unset vars for the active mode."""
    _, ps_raw, _ = await _capture(
        [
            *BASE_COMPOSE,
            "--profile",
            "tracing",
            "--profile",
            "profiling",
            "ps",
            "--format",
            "json",
        ],
        timeout=6.0,
    )
    items = _parse_compose_ps(ps_raw)
    states = {
        str(item.get("Service", "")): str(item.get("State", "")) for item in items
    }
    app_running = states.get("app") == "running"
    pyroscope = states.get("pyroscope") == "running"
    flags = await _get_runtime_flags(app_running)
    if flags is not None:
        if not flags.get("rate_limit_enabled", True):
            return (
                _compose_for("fuzz", pyroscope),
                {"VALIDATION_RATE_LIMIT_ENABLED": "false"},
                (),
            )
        if not flags.get("sentry_enabled") and "tempo" in str(
            flags.get("otel_endpoint", "")
        ):
            return (
                _compose_for("validation", pyroscope),
                {"VALIDATION_RATE_LIMIT_ENABLED": "true"},
                (),
            )
    if states.get("tempo") == "running":
        return (
            _compose_for("validation", pyroscope),
            {"VALIDATION_RATE_LIMIT_ENABLED": "true"},
            (),
        )
    return (
        _compose_for("normal", pyroscope),
        {},
        ("VALIDATION_RATE_LIMIT_ENABLED",),
    )


def _probe_nginx_sync() -> list[str]:
    lines: list[str] = []
    checks = [
        ("http://127.0.0.1/health/live", 200, "public health"),
        ("http://127.0.0.1/", 200, "SPA root + security headers"),
        ("http://127.0.0.1/metrics", 404, "blocked /metrics"),
        ("http://127.0.0.1/docs", 404, "blocked /docs"),
        ("http://127.0.0.1/redoc", 404, "blocked /redoc"),
        ("http://127.0.0.1/openapi.json", 404, "blocked /openapi.json"),
    ]
    for url, expected, label in checks:
        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                code = resp.status
                headers = {k.lower(): v for k, v in resp.headers.items()}
        except urllib.error.HTTPError as exc:
            code = exc.code
            headers = {k.lower(): v for k, v in exc.headers.items()}
        except Exception as exc:
            lines.append(f"[FAIL] {label} ({url}): {exc}")
            continue

        status_tag = "PASS" if code == expected else "FAIL"
        lines.append(f"[{status_tag}] {label}: HTTP {code} (expected {expected})")
        if url.endswith("/") and code == 200:
            for hdr in (
                "server",
                "x-content-type-options",
                "x-frame-options",
                "referrer-policy",
                "permissions-policy",
                "content-security-policy",
            ):
                lines.append(f"  {hdr}: {headers.get(hdr, '<MISSING>')}")
        if url.endswith("/health/live"):
            lines.append(f"  x-request-id: {headers.get('x-request-id', '<MISSING>')}")
    return lines


async def _apply_mode(base_mode: str, *, pyroscope: bool = False) -> int:
    if base_mode == "normal":
        await _run_step([*BASE_COMPOSE, "stop", "tempo"], ignore_error=True)
    if not pyroscope:
        await _run_step([*BASE_COMPOSE, "stop", "pyroscope"], ignore_error=True)

    env_ovr: dict[str, str] = {}
    unset_vars: tuple[str, ...] = ()
    if base_mode == "validation":
        env_ovr = {"VALIDATION_RATE_LIMIT_ENABLED": "true"}
    elif base_mode == "fuzz":
        env_ovr = {"VALIDATION_RATE_LIMIT_ENABLED": "false"}
    else:
        unset_vars = ("VALIDATION_RATE_LIMIT_ENABLED",)

    rc = await _run_step(
        [*_compose_for(base_mode, pyroscope), "up", "-d"],
        env_overrides=env_ovr,
        unset_env=unset_vars,
    )
    if rc != 0:
        return rc
    return await _run_step([*BASE_COMPOSE, "restart", "nginx"])


async def _action_rebuild_app() -> int:
    compose_cmd, env_ovr, unset_vars = await _detect_compose_mode()
    rc = await _run_step(
        [*compose_cmd, "up", "-d", "--build", "--wait", "app", "worker"],
        env_overrides=env_ovr,
        unset_env=unset_vars,
    )
    if rc != 0:
        return rc
    return await _run_step([*BASE_COMPOSE, "restart", "nginx"])


async def _action_stop_stack() -> int:
    return await _run_step(
        [*BASE_COMPOSE, "--profile", "tracing", "--profile", "profiling", "down"]
    )


async def _action_reset_volumes() -> int:
    return await _run_step(
        [*BASE_COMPOSE, "--profile", "tracing", "--profile", "profiling", "down", "-v"]
    )


async def _action_seed_admin() -> int:
    if not (REPO_ROOT / ".env.seeder").exists():
        _append_log("[error] .env.seeder not found. Copy .env.seeder.example first.")
        return 1
    rc, app_id, _ = await _capture([*BASE_COMPOSE, "ps", "-q", "app"], timeout=5.0)
    if rc == 0 and app_id.strip():
        return await _run_step(
            [
                *BASE_COMPOSE,
                "exec",
                "-T",
                "app",
                "/app/.venv/bin/python",
                "-m",
                "app.cli",
            ]
        )
    return await _run_step([sys.executable, "-m", "app.cli"])


async def _action_migrate_db() -> int:
    return await _run_step(
        [
            *BASE_COMPOSE,
            "exec",
            "-T",
            "app",
            "/app/.venv/bin/alembic",
            "upgrade",
            "head",
        ]
    )


async def _action_restart_nginx() -> int:
    return await _run_step([*BASE_COMPOSE, "restart", "nginx"])


async def _action_backup_db() -> int:
    if shutil.which("pg_dump"):
        return await _run_step(
            [sys.executable, "scripts/backup_db.py"],
            env_overrides={"BACKUP_ENABLED": "True"},
        )
    _append_log("[info] pg_dump not on host PATH; using postgres container pg_dump")
    backups_dir = REPO_ROOT / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_file = backups_dir / f"backup_{ts}.sql"
    rc, out, err = await _capture(
        [
            *BASE_COMPOSE,
            "exec",
            "-T",
            "postgres",
            "pg_dump",
            "-U",
            "devflow",
            "-d",
            "devflow",
            "--no-owner",
            "--no-privileges",
        ],
        timeout=60.0,
    )
    if rc != 0:
        if err:
            _append_log(err)
        return rc
    out_file.write_text(out, encoding="utf-8")
    _append_log(f"Backup written to {out_file}")
    return 0


async def _action_redis_list_rl() -> int:
    return await _run_step(
        [*BASE_COMPOSE, "exec", "-T", "redis", "redis-cli", "KEYS", "rl:*"]
    )


async def _action_redis_clear_rl() -> int:
    shell_cmd = (
        'keys=$(redis-cli KEYS "rl:*"); '
        'if [ -n "$keys" ]; then redis-cli DEL $keys; '
        'else echo "0 matching keys"; fi'
    )
    return await _run_step(
        [*BASE_COMPOSE, "exec", "-T", "redis", "sh", "-c", shell_cmd]
    )


async def _action_check_lint() -> int:
    for cmd in (
        ["uv", "run", "ruff", "check", "."],
        ["uv", "run", "ruff", "format", "--check", "."],
        ["uv", "run", "mypy", "app"],
    ):
        rc = await _run_step(cmd)
        if rc != 0:
            return rc
    return 0


async def _action_check_pytest() -> int:
    _append_log(
        "[note] ensuring postgres is up; pytest drops/recreates tables on local DB."
    )
    pg_rc = await _run_step([*BASE_COMPOSE, "up", "-d", "--wait", "postgres"])
    if pg_rc != 0:
        return pg_rc
    return await _run_step(
        [
            "uv",
            "run",
            "pytest",
            "-q",
            "--cov=app",
            "--cov-report=term-missing",
            "--cov-fail-under=75",
        ],
        env_overrides={"OTEL_EXPORTER_OTLP_ENDPOINT": "", "SENTRY_DSN": ""},
    )


async def _action_check_all() -> int:
    _append_log("[1/5] Ruff format + check + Mypy...")
    for cmd in (
        ["uv", "run", "ruff", "format", "."],
        ["uv", "run", "ruff", "check", "--fix", "."],
        ["uv", "run", "ruff", "check", "."],
        ["uv", "run", "mypy", "app"],
    ):
        rc = await _run_step(cmd)
        if rc != 0:
            return rc
    _append_log("[2/5] Starting PostgreSQL & running Pytest...")
    return await _action_check_pytest()


async def _action_check_nginx_security() -> int:
    lines = await asyncio.to_thread(_probe_nginx_sync)
    for line in lines:
        _append_log(line)
    return 1 if any(line.startswith("[FAIL]") for line in lines) else 0


async def _action_stop_rabbitmq() -> int:
    return await _run_step([*BASE_COMPOSE, "stop", "rabbitmq"])


async def _action_start_rabbitmq() -> int:
    return await _run_step([*BASE_COMPOSE, "start", "rabbitmq"])


async def _run_invariant_suite(suite: str) -> int:
    return await _run_step(
        [sys.executable, "scripts/verify_invariants.py", "--suite", suite]
    )


async def _ensure_benchmark_safe_mode() -> bool:
    flags = await _get_runtime_flags(True)
    if flags is None:
        _append_log("[abort] App container is not running or unreachable.")
        return False
    if flags.get("sentry_enabled"):
        _append_log(
            "[abort] SENTRY_DSN is enabled! Switch to Fuzz Mode (Rate Limit OFF) first."
        )
        return False
    if flags.get("rate_limit_enabled"):
        _append_log(
            "[abort] RATE_LIMIT_ENABLED is True! Switch to Fuzz Mode (Rate Limit OFF) first."
        )
        return False
    return True


async def _action_bench_setup() -> int:
    if not await _ensure_benchmark_safe_mode():
        return 1
    return await _run_step([sys.executable, "scripts/k6/setup_bench.py"])


async def _run_k6_workload(workload: str, tag: str) -> int:
    if not await _ensure_benchmark_safe_mode():
        return 1
    if not (REPO_ROOT / "scripts" / "k6" / "bench_data.json").exists():
        _append_log(
            "[info] bench_data.json missing; seeding benchmark dataset first..."
        )
        rc = await _run_step([sys.executable, "scripts/k6/setup_bench.py"])
        if rc != 0:
            return rc
    if workload == "w3":
        cmd = [
            sys.executable,
            "scripts/k6/run_bench.py",
            "--workload",
            "w3",
            "--ws-vus",
            "30",
            "--api-vus",
            "20",
            "--duration-sec",
            "35",
            "--tag",
            tag,
        ]
    else:
        cmd = [
            sys.executable,
            "scripts/k6/run_bench.py",
            "--workload",
            workload,
            "--vus",
            "5",
            "20",
            "50",
            "100",
            "--duration",
            "20s",
            "--tag",
            tag,
        ]
    return await _run_step(cmd)


async def _restart_single_service(service: str) -> int:
    if service == "tempo":
        compose_cmd = [*BASE_COMPOSE, "--profile", "tracing"]
    elif service == "pyroscope":
        compose_cmd = [*BASE_COMPOSE, "--profile", "profiling"]
    else:
        compose_cmd = BASE_COMPOSE
    rc = await _run_step([*compose_cmd, "restart", service])
    if rc != 0:
        return rc
    if service in ("app", "frontend"):
        return await _run_step([*BASE_COMPOSE, "restart", "nginx"])
    return 0


async def _reset_single_service(service: str) -> int:
    compose_cmd, env_ovr, unset_vars = await _detect_compose_mode()
    if service == "postgres":
        rc = await _run_step([*BASE_COMPOSE, "up", "-d", "--wait", "postgres"])
        if rc != 0:
            return rc
        sql = (
            "DROP SCHEMA public CASCADE; "
            "CREATE SCHEMA public; "
            "CREATE EXTENSION IF NOT EXISTS pg_trgm;"
        )
        rc = await _run_step(
            [
                *BASE_COMPOSE,
                "exec",
                "-T",
                "postgres",
                "psql",
                "-U",
                "devflow",
                "-d",
                "devflow",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                sql,
            ]
        )
        if rc != 0:
            return rc
        rc = await _run_step(
            [
                *compose_cmd,
                "up",
                "-d",
                "--force-recreate",
                "--no-deps",
                "app",
                "worker",
            ],
            env_overrides=env_ovr,
            unset_env=unset_vars,
        )
        if rc != 0:
            return rc
        return await _run_step([*BASE_COMPOSE, "restart", "nginx"])

    if service == "loki":
        _, vol_raw, _ = await _capture(
            [
                "docker",
                "inspect",
                "-f",
                '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}}{{end}}{{end}}',
                "devflow-loki",
            ],
            timeout=5.0,
        )
        vol_name = vol_raw.strip()
        await _run_step([*BASE_COMPOSE, "stop", "promtail", "loki"], ignore_error=True)
        await _run_step([*BASE_COMPOSE, "rm", "-f", "loki"], ignore_error=True)
        if vol_name:
            await _run_step(["docker", "volume", "rm", vol_name], ignore_error=True)
        return await _run_step([*BASE_COMPOSE, "up", "-d", "loki", "promtail"])

    if service == "redis":
        return await _run_step(
            [*BASE_COMPOSE, "exec", "-T", "redis", "redis-cli", "FLUSHDB"]
        )

    has_tracing = "tracing" in compose_cmd
    has_profiling = "profiling" in compose_cmd
    if service == "tempo":
        target_compose = _compose_for("validation", has_profiling)
    elif service == "pyroscope":
        target_compose = _compose_for("validation" if has_tracing else "normal", True)
    else:
        target_compose = compose_cmd

    rc = await _run_step(
        [*target_compose, "up", "-d", "--force-recreate", "--no-deps", service],
        env_overrides=env_ovr,
        unset_env=unset_vars,
    )
    if rc != 0:
        return rc
    if service in ("app", "frontend"):
        return await _run_step([*BASE_COMPOSE, "restart", "nginx"])
    return 0


MODES: dict[str, tuple[str, str]] = {
    "mode_normal": ("normal", "Switch to Normal Mode"),
    "mode_validation": ("validation", "Switch to Validation Mode"),
    "mode_fuzz": ("fuzz", "Switch to Fuzz Mode (Rate Limit OFF)"),
}

ActionHandler = Callable[[], Awaitable[int]]
ACTIONS: dict[str, tuple[str, bool, ActionHandler]] = {
    "rebuild_app": ("Rebuild App + Worker (Keep Mode)", False, _action_rebuild_app),
    "stop_stack": ("Stop All Containers", False, _action_stop_stack),
    "reset_volumes": ("Reset Stack & Delete Volumes", True, _action_reset_volumes),
    "seed_admin": ("Seed Admin User", False, _action_seed_admin),
    "migrate_db": ("Run Alembic Migrations", False, _action_migrate_db),
    "restart_nginx": ("Restart Nginx", False, _action_restart_nginx),
    "backup_db": ("Backup PostgreSQL DB", False, _action_backup_db),
    "redis_list_rl": ("Inspect Redis rl:* Keys", False, _action_redis_list_rl),
    "redis_clear_rl": ("Clear Redis rl:* Keys", False, _action_redis_clear_rl),
    "check_lint": ("Run Ruff + Mypy", False, _action_check_lint),
    "check_pytest": ("Run Pytest Suite", True, _action_check_pytest),
    "check_all": (
        "Run Full Check (Format + Lint + Mypy + Pytest)",
        True,
        _action_check_all,
    ),
    "check_nginx": (
        "Check Nginx Isolation & Headers",
        False,
        _action_check_nginx_security,
    ),
    "stop_rabbitmq": ("Chaos: Stop RabbitMQ", False, _action_stop_rabbitmq),
    "start_rabbitmq": ("Chaos: Start RabbitMQ", False, _action_start_rabbitmq),
    "verify_phase_c": (
        "Phase C: Verify All Invariants (Nginx + C.1-C.4)",
        True,
        lambda: _run_invariant_suite("all"),
    ),
    "verify_c2": (
        "Phase C.2: Verify 413 Body Size Limits",
        False,
        lambda: _run_invariant_suite("c2"),
    ),
    "verify_c3": (
        "Phase C.3: Verify WS Auth (4001) & Cap (4008)",
        True,
        lambda: _run_invariant_suite("c3"),
    ),
    "verify_c4": (
        "Phase C.4: Verify Refresh Race & Revocation",
        True,
        lambda: _run_invariant_suite("c4"),
    ),
    "bench_setup": ("Phase D: Seed k6 Benchmark Dataset", True, _action_bench_setup),
}


@panel_app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return HTMLResponse(
        HTML_PATH.read_text(encoding="utf-8"),
        headers={"Cache-Control": "no-store"},
    )


@panel_app.get("/api/status")
async def api_status() -> JSONResponse:
    ps_task = _capture(
        [
            *BASE_COMPOSE,
            "--profile",
            "tracing",
            "--profile",
            "profiling",
            "ps",
            "--format",
            "json",
        ],
        timeout=6.0,
    )
    stats_task = _capture(
        [
            "docker",
            "stats",
            "--no-stream",
            "--format",
            "{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}",
        ],
        timeout=6.0,
    )
    (_, ps_raw, _), (_, stats_raw, _) = await asyncio.gather(ps_task, stats_task)

    ps_items = _parse_compose_ps(ps_raw)
    stats_by_name: dict[str, dict[str, str]] = {}
    for line in stats_raw.splitlines():
        parts = line.split("\t")
        if len(parts) == 4:
            stats_by_name[parts[0]] = {
                "cpu": parts[1],
                "mem_usage": parts[2],
                "mem_pct": parts[3],
            }

    services: dict[str, dict[str, object]] = {}
    for item in ps_items:
        svc = str(item.get("Service", ""))
        name = str(item.get("Name", ""))
        st = stats_by_name.get(name, {})
        services[svc] = {
            "name": name,
            "state": item.get("State", "unknown"),
            "health": item.get("Health", ""),
            "cpu": st.get("cpu", "-"),
            "mem_usage": st.get("mem_usage", "-"),
            "mem_pct": st.get("mem_pct", "-"),
        }

    for svc in ALL_SERVICES:
        services.setdefault(
            svc,
            {
                "name": f"devflow-{svc}",
                "state": "stopped",
                "health": "",
                "cpu": "-",
                "mem_usage": "-",
                "mem_pct": "-",
            },
        )

    app_running = services.get("app", {}).get("state") == "running"
    flags = await _get_runtime_flags(app_running)

    if not app_running:
        mode = "stopped"
    elif flags is None:
        mode = "unknown"
    elif not flags["rate_limit_enabled"]:
        mode = "fuzz"
    elif (
        not flags["sentry_enabled"]
        and "tempo" in str(flags["otel_endpoint"])
        and services.get("tempo", {}).get("state") == "running"
    ):
        mode = "validation"
    else:
        mode = "normal"

    mailpit_port = _read_env_value("MAILPIT_UI_PORT", "8025")
    adminer_port = _read_env_value("ADMINER_PORT", "8080")
    links = [
        {
            **link,
            "url": link["url"].format(
                mailpit_port=mailpit_port, adminer_port=adminer_port
            ),
            "service": services.get(link["id"], {"state": "stopped", "health": ""}),
        }
        for link in SERVICE_LINKS
    ]

    return JSONResponse(
        {
            "mode": mode,
            "flags": flags,
            "links": links,
            "services": services,
            "service_order": list(ALL_SERVICES),
            "job": _current_job,
        }
    )


async def _execute_job(handler: ActionHandler) -> None:
    rc = 1
    try:
        rc = await handler()
    except asyncio.CancelledError:
        _append_log("[cancelled] job stopped by user")
        rc = 130
    except Exception as exc:
        _append_log(f"[exception] {exc}")
        rc = 1
    finally:
        _current_job["returncode"] = rc
        if rc == 0:
            _current_job["status"] = "succeeded"
        elif rc == 130:
            _current_job["status"] = "cancelled"
        else:
            _current_job["status"] = "failed"
        _current_job["finished_at"] = datetime.now(UTC).isoformat()


async def _start_job(label: str, handler: ActionHandler) -> JSONResponse:
    async with _job_lock:
        existing = _job_state["task"]
        if existing is not None and not existing.done():
            raise HTTPException(
                status_code=409,
                detail=f"Action already running: {_current_job.get('action')}",
            )

        job_id = str(uuid4())[:8]
        _current_job.update(
            {
                "job_id": job_id,
                "action": label,
                "status": "running",
                "returncode": None,
                "started_at": datetime.now(UTC).isoformat(),
                "finished_at": None,
                "lines": [f"=== {label} ==="],
            }
        )
        _job_state["task"] = asyncio.create_task(_execute_job(handler))

    return JSONResponse({"job_id": job_id, "status": "running"})


_TAG_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_BENCH_WORKLOADS = {
    "bench_w1": ("w1", "Phase D: Run k6 W1 Auth CPU"),
    "bench_w2": ("w2", "Phase D: Run k6 W2 Vocab DB"),
    "bench_w3": ("w3", "Phase D: Run k6 W3 Mixed + WS"),
}


@panel_app.post("/api/actions/{action_id}")
async def run_action(
    action_id: str,
    confirm: bool = Query(default=False),
    tag: str = Query(default="live"),
    pyroscope: bool = Query(default=False),
) -> JSONResponse:
    if action_id in MODES:
        base_mode, base_label = MODES[action_id]
        label = f"{base_label} + Pyroscope" if pyroscope else base_label
        return await _start_job(
            label,
            lambda: _apply_mode(base_mode, pyroscope=pyroscope),
        )

    if action_id in _BENCH_WORKLOADS:
        if not confirm:
            raise HTTPException(status_code=400, detail="Confirmation required")
        if not _TAG_RE.fullmatch(tag):
            raise HTTPException(
                status_code=400, detail="Tag must match ^[A-Za-z0-9_-]{1,32}$"
            )
        workload, base_label = _BENCH_WORKLOADS[action_id]
        return await _start_job(
            f"{base_label} ({tag})", lambda: _run_k6_workload(workload, tag)
        )

    entry = ACTIONS.get(action_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Unknown action")

    label, requires_confirm, handler = entry
    if requires_confirm and not confirm:
        raise HTTPException(status_code=400, detail="Confirmation required")
    return await _start_job(label, handler)


@panel_app.post("/api/services/{service}/restart")
async def restart_service(service: str) -> JSONResponse:
    if service not in ALL_SERVICES:
        raise HTTPException(status_code=404, detail="Unknown service")
    return await _start_job(
        f"Restart Service: {service}",
        lambda: _restart_single_service(service),
    )


@panel_app.post("/api/services/{service}/reset")
async def reset_service(
    service: str,
    confirm: bool = Query(default=False),
) -> JSONResponse:
    if service not in ALL_SERVICES:
        raise HTTPException(status_code=404, detail="Unknown service")
    if not confirm:
        raise HTTPException(status_code=400, detail="Confirmation required")
    return await _start_job(
        f"Reset Service: {service}",
        lambda: _reset_single_service(service),
    )


@panel_app.post("/api/jobs/cancel")
async def cancel_job() -> JSONResponse:
    proc = _active_proc["proc"]
    if proc is not None and proc.returncode is None:
        with suppress(ProcessLookupError):
            proc.terminate()
    task = _job_state["task"]
    if task is not None and not task.done():
        task.cancel()
        return JSONResponse({"status": "cancelling"})
    return JSONResponse({"status": "idle"})


@panel_app.get("/api/jobs/current")
async def current_job() -> JSONResponse:
    return JSONResponse(_current_job)


if __name__ == "__main__":
    print("DevFlow Local Control Panel -> http://127.0.0.1:9999")
    uvicorn.run(panel_app, host="127.0.0.1", port=9999, log_level="warning")
