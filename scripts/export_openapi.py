import argparse
import json
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _ensure_import_env() -> None:
    os.environ.setdefault("SECRET_KEY", "openapi-export-only-secret-0123456789abcdef")
    os.environ.setdefault(
        "HEALTH_CHECK_SECRET", "openapi-export-health-0123456789abcdef"
    )
    os.environ.setdefault("METRICS_SECRET", "openapi-export-metrics-0123456789abcdef")
    os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")
    os.environ.setdefault("OTEL_ENABLED", "false")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Export FastAPI OpenAPI schema to JSON without running external services."
        )
    )
    parser.add_argument(
        "--output",
        "-o",
        default="",
        help="Optional output path. Writes to stdout when omitted.",
    )
    args = parser.parse_args()

    _ensure_import_env()
    from app.main import app

    schema_json = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(schema_json, encoding="utf-8")
    else:
        print(schema_json, end="")


if __name__ == "__main__":
    main()
