import io
import json
import logging
from uuid import uuid4

from app.logging_config import JsonFormatter, RequestIdFilter, request_id_var


def test_json_formatter_includes_contract_metadata_and_nested_extra():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter(service="devflow-api", environment="production"))
    handler.addFilter(RequestIdFilter())

    test_logger = logging.getLogger("tests.infra.structured_logging")
    test_logger.handlers.clear()
    test_logger.addHandler(handler)
    test_logger.setLevel(logging.INFO)
    test_logger.propagate = False

    rid = "req-abc-123"
    uid = uuid4()
    token = request_id_var.set(rid)
    try:
        test_logger.info(
            "word created",
            extra={"user_id": 42, "job_id": uid, "word": "resilient"},
        )
    finally:
        request_id_var.reset(token)
        test_logger.handlers.clear()

    parsed = json.loads(stream.getvalue().strip())
    assert parsed["severity"] == "INFO"
    assert parsed["level"] == "INFO"
    assert parsed["service"] == "devflow-api"
    assert parsed["environment"] == "production"
    assert parsed["logger"] == "tests.infra.structured_logging"
    assert parsed["message"] == "word created"
    assert parsed["request_id"] == rid
    assert parsed["extra"] == {
        "user_id": 42,
        "job_id": str(uid),
        "word": "resilient",
    }


def test_json_formatter_omits_extra_when_none_supplied():
    formatter = JsonFormatter(service="devflow-worker", environment="development")
    record = logging.LogRecord(
        name="app.worker",
        level=logging.WARNING,
        pathname=__file__,
        lineno=20,
        msg="worker ping",
        args=(),
        exc_info=None,
    )
    RequestIdFilter().filter(record)
    parsed = json.loads(formatter.format(record))

    assert parsed["service"] == "devflow-worker"
    assert parsed["environment"] == "development"
    assert parsed["request_id"] == "-"
    assert "extra" not in parsed
