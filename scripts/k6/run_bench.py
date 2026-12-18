"""Orchestrate Phase D k6 runs with synchronized container & Prometheus sampling."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import threading
import time
from pathlib import Path

import httpx

K6_DIR = Path(__file__).resolve().parent
RESULTS_DIR = K6_DIR / "results"


def _sample_prometheus() -> dict[str, object]:
    out: dict[str, object] = {}
    with httpx.Client(base_url="http://127.0.0.1:9090", timeout=3.0) as client:
        for metric in ("db_pool_checkedout", "db_pool_size", "db_pool_max_overflow"):
            r = client.get("/api/v1/query", params={"query": metric})
            if r.status_code == 200:
                res = r.json().get("data", {}).get("result", [])
                out[metric] = float(res[0]["value"][1]) if res else None
        ar = client.get("/api/v1/alerts")
        if ar.status_code == 200:
            out["alerts"] = [
                f"{a['labels'].get('alertname')}:{a.get('state')}"
                for a in ar.json().get("data", {}).get("alerts", [])
                if a.get("state") in ("pending", "firing")
            ]
    return out


def _sample_docker_stats() -> dict[str, dict[str, str]]:
    res = subprocess.run(
        [
            "docker",
            "stats",
            "--no-stream",
            "--format",
            "{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    stats: dict[str, dict[str, str]] = {}
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 4:
            stats[parts[0]] = {"cpu": parts[1], "mem": parts[2], "mem_pct": parts[3]}
    return stats


def _monitor_loop(stop_evt: threading.Event, samples: list[dict[str, object]]) -> None:
    while True:
        try:
            prom = _sample_prometheus()
            dstats = _sample_docker_stats()
            samples.append(
                {
                    "ts": time.time(),
                    "prom": prom,
                    "containers": {
                        k: v
                        for k, v in dstats.items()
                        if any(
                            s in k
                            for s in (
                                "app",
                                "worker",
                                "postgres",
                                "redis",
                                "rabbitmq",
                                "nginx",
                            )
                        )
                    },
                }
            )
        except Exception as exc:
            samples.append({"ts": time.time(), "error": str(exc)})
        if stop_evt.wait(4.0):
            break


def _metric_vals(metrics: dict[str, object], key: str) -> dict[str, float]:
    block = metrics.get(key)
    if not isinstance(block, dict):
        return {}
    inner = block.get("values")
    return inner if isinstance(inner, dict) else block


def _extract_k6_metrics(summary_path: Path) -> dict[str, object]:
    raw = json.loads(summary_path.read_text(encoding="utf-8"))
    m = raw.get("metrics", {})
    dur = _metric_vals(m, "http_req_duration")
    reqs = _metric_vals(m, "http_reqs")
    failed = _metric_vals(m, "http_req_failed")

    def _pick_dur(key: str) -> dict[str, float | None]:
        vals = _metric_vals(m, key)
        if not vals:
            return {}
        return {
            "p50_ms": round(float(vals.get("med", 0.0)), 2),
            "p95_ms": round(float(vals.get("p(95)", 0.0)), 2),
            "p99_ms": round(float(vals.get("p(99)", 0.0)), 2),
            "max_ms": round(float(vals.get("max", 0.0)), 2),
        }

    fail_val = failed.get("value", failed.get("rate", 0.0))
    out: dict[str, object] = {
        "rps": round(float(reqs.get("rate", 0.0)), 2),
        "total_reqs": int(reqs.get("count", 0)),
        "failed_pct": round(float(fail_val) * 100.0, 2),
        "p50_ms": round(float(dur.get("med", 0.0)), 2),
        "p95_ms": round(float(dur.get("p(95)", 0.0)), 2),
        "p99_ms": round(float(dur.get("p(99)", 0.0)), 2),
        "max_ms": round(float(dur.get("max", 0.0)), 2),
    }
    for extra in (
        "auth_login_duration",
        "auth_signup_duration",
        "op_list_words_duration",
        "op_search_trgm_duration",
        "op_due_words_duration",
        "op_review_word_duration",
        "mixed_login_duration",
        "mixed_review_duration",
    ):
        picked = _pick_dur(extra)
        if picked:
            out[extra] = picked
    for cnt in ("ws_notifications_received", "ws_errors"):
        vals = _metric_vals(m, cnt)
        if vals:
            out[cnt] = int(vals.get("count", 0))
    ws_ok = _metric_vals(m, "ws_connected_ok")
    if ws_ok:
        ws_val = ws_ok.get("value", ws_ok.get("rate", 0.0))
        out["ws_connected_ok_pct"] = round(float(ws_val) * 100.0, 2)
    return out


def _run_k6_step(
    script_name: str, summary_name: str, env_args: list[str]
) -> dict[str, object]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = RESULTS_DIR / summary_name
    if summary_path.exists():
        summary_path.unlink()

    samples: list[dict[str, object]] = []
    stop_evt = threading.Event()
    mon = threading.Thread(target=_monitor_loop, args=(stop_evt, samples), daemon=True)
    mon.start()

    cmd = [
        "docker",
        "run",
        "--rm",
        "--network",
        "devflow_default",
        "-v",
        f"{K6_DIR}:/scripts",
    ]
    for e in env_args:
        cmd.extend(["-e", e])
    cmd.extend(
        [
            "grafana/k6:latest",
            "run",
            "--summary-trend-stats=avg,min,med,max,p(90),p(95),p(99)",
            f"--summary-export=/scripts/results/{summary_name}",
            f"/scripts/{script_name}",
        ]
    )
    try:
        subprocess.run(cmd, check=False)
    finally:
        stop_evt.set()
        mon.join(timeout=2.0)

    metrics = _extract_k6_metrics(summary_path)
    peak_checkedout = max(
        (
            s.get("prom", {}).get("db_pool_checkedout") or 0
            for s in samples
            if isinstance(s.get("prom"), dict)
        ),
        default=0,
    )
    alerts = sorted(
        {
            a
            for s in samples
            if isinstance(s.get("prom"), dict)
            for a in (s["prom"].get("alerts") or [])
        }
    )
    peak_app_cpu = max(
        (
            float(
                next(
                    (
                        v["cpu"].rstrip("%")
                        for k, v in s.get("containers", {}).items()
                        if "app" in k
                    ),
                    "0",
                )
            )
            for s in samples
            if "containers" in s
        ),
        default=0.0,
    )
    peak_pg_cpu = max(
        (
            float(
                next(
                    (
                        v["cpu"].rstrip("%")
                        for k, v in s.get("containers", {}).items()
                        if "postgres" in k
                    ),
                    "0",
                )
            )
            for s in samples
            if "containers" in s
        ),
        default=0.0,
    )
    return {
        "metrics": metrics,
        "peak_db_pool_checkedout": peak_checkedout,
        "peak_app_cpu_pct": round(peak_app_cpu, 2),
        "peak_postgres_cpu_pct": round(peak_pg_cpu, 2),
        "alerts": alerts,
        "last_containers": samples[-1].get("containers", {}) if samples else {},
    }


async def _refresh_user_token(
    client: httpx.AsyncClient, sem: asyncio.Semaphore, user: dict[str, object]
) -> dict[str, object]:
    async with sem:
        r = await client.post(
            "/api/v1/auth/login",
            json={"email": user["email"], "password": user["password"]},
        )
        r.raise_for_status()
        return {**user, "access_token": r.json()["access_token"]}


def _ensure_fresh_tokens() -> None:
    bench_path = K6_DIR / "bench_data.json"
    if not bench_path.exists():
        return
    data = json.loads(bench_path.read_text(encoding="utf-8"))
    users = data.get("users", [])
    if not users:
        return

    async def _run() -> list[dict[str, object]]:
        sem = asyncio.Semaphore(8)
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1", timeout=30.0
        ) as client:
            return await asyncio.gather(
                *[_refresh_user_token(client, sem, u) for u in users]
            )

    print(f"[INFO] Refreshing fresh 15m JWTs for {len(users)} benchmark users...")
    data["users"] = asyncio.run(_run())
    bench_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workload", choices=["w1", "w2", "w3"], required=True)
    parser.add_argument("--vus", type=int, nargs="+", default=[5, 20, 50, 100])
    parser.add_argument("--duration", default="20s")
    parser.add_argument("--tag", default="baseline")
    parser.add_argument("--ws-vus", type=int, default=30)
    parser.add_argument("--api-vus", type=int, default=20)
    parser.add_argument("--duration-sec", type=int, default=35)
    args = parser.parse_args()

    if args.workload in ("w2", "w3"):
        _ensure_fresh_tokens()

    if args.workload == "w3":
        res = _run_k6_step(
            "w3_mixed_ws.js",
            f"w3_{args.tag}.json",
            [
                f"WS_VUS={args.ws_vus}",
                f"API_VUS={args.api_vus}",
                f"DURATION_SEC={args.duration_sec}",
            ],
        )
        print(f"\n=== W3 ({args.tag}) WS={args.ws_vus}, API={args.api_vus} ===")
        print(json.dumps(res, indent=2))
        return

    script = "w1_auth_cpu.js" if args.workload == "w1" else "w2_vocab_db.js"
    all_steps: list[dict[str, object]] = []
    for vu in args.vus:
        print(
            f"\n--- Running {args.workload.upper()} ({args.tag}) VUs={vu} duration={args.duration} ---"
        )
        res = _run_k6_step(
            script,
            f"{args.workload}_{args.tag}_vu{vu}.json",
            [f"VUS={vu}", f"DURATION={args.duration}"],
        )
        row = {"vus": vu, **res}
        all_steps.append(row)
        print(json.dumps(row, indent=2))
        time.sleep(5)

    out_report = RESULTS_DIR / f"{args.workload}_{args.tag}_report.json"
    out_report.write_text(json.dumps(all_steps, indent=2), encoding="utf-8")
    print(f"\n[SAVED] Combined report -> {out_report}")


if __name__ == "__main__":
    main()
