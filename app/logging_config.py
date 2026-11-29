import json
import logging as stdlib_logging
import os
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

from app.tracing import get_current_trace_ids

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_STANDARD_LOG_RECORD_ATTRS = frozenset(
    stdlib_logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()
    | {"message", "asctime", "request_id", "color_message"}
)


class RequestIdFilter(stdlib_logging.Filter):
    def filter(self, record: stdlib_logging.LogRecord) -> bool:
        record.request_id = request_id_var.get() or "-"
        return True


class JsonFormatter(stdlib_logging.Formatter):
    def __init__(
        self,
        service: str = "devflow-api",
        environment: str | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.environment = environment

    def format(self, record: stdlib_logging.LogRecord) -> str:
        env = self.environment or os.getenv("ENVIRONMENT", "development")
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "level": record.levelname,
            "service": self.service,
            "environment": env,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }

        trace_id, span_id = get_current_trace_ids()
        if trace_id is not None:
            payload["trace_id"] = trace_id
            payload["span_id"] = span_id

        extra = {
            key: value
            for key, value in record.__dict__.items()
            if key not in _STANDARD_LOG_RECORD_ATTRS and not key.startswith("_")
        }
        if extra:
            payload["extra"] = extra

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


def setup_logging(
    service: str = "devflow-api",
    environment: str | None = None,
) -> None:
    handler = stdlib_logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service=service, environment=environment))
    handler.addFilter(RequestIdFilter())

    root = stdlib_logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(stdlib_logging.INFO)
