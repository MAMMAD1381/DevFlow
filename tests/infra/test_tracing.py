import io
import json
import logging

from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.logging_config import JsonFormatter, RequestIdFilter
from app.rabbitmq import RabbitMQ
from app.tracing import setup_tracing

_REAL_PUBLISH = RabbitMQ.publish


async def test_api_db_and_rabbitmq_propagate_same_trace_id(client, monkeypatch):
    provider = setup_tracing(service_name="devflow-api")
    assert provider is not None

    exporter = InMemorySpanExporter()
    processor = SimpleSpanProcessor(exporter)
    provider.add_span_processor(processor)

    try:
        exporter.clear()

        await client.post(
            "/api/v1/auth/login",
            json={"email": "trace@example.com", "password": "wrong-password"},
        )

        published_messages = []

        class _CaptureExchange:
            async def publish(self, message, routing_key=""):
                published_messages.append(message)

        class _CaptureChannel:
            is_closed = False
            default_exchange = _CaptureExchange()

            async def declare_queue(self, name, durable=True):
                return None

        capture_channel = _CaptureChannel()

        def _get_capture_channel():
            return capture_channel

        monkeypatch.setattr(RabbitMQ, "get_channel", _get_capture_channel)

        tracer = trace.get_tracer(__name__)
        with tracer.start_as_current_span("api.request.enqueue") as root_span:
            root_trace_id = root_span.get_span_context().trace_id
            ok = await _REAL_PUBLISH("devflow_notifications", {"job_id": "abc"})
            assert ok is True

        assert len(published_messages) == 1
        sent_msg = published_messages[0]
        assert "traceparent" in sent_msg.headers

        class _ConsumedMessage:
            def __init__(self, body, headers):
                self.body = body
                self.headers = headers
                self.acked = False

            async def ack(self):
                self.acked = True

            async def nack(self, requeue: bool = True):
                pass

        incoming_msg = _ConsumedMessage(sent_msg.body, dict(sent_msg.headers))

        class _FakeQueueIter:
            def __init__(self, msgs):
                self._iter = iter(msgs)

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            def __aiter__(self):
                return self

            async def __anext__(self):
                try:
                    return next(self._iter)
                except StopIteration as exc:
                    raise StopAsyncIteration from exc

        class _FakeQueue:
            def __init__(self, msgs):
                self._msgs = msgs

            def iterator(self):
                return _FakeQueueIter(self._msgs)

        class _FakeConsumeChannel:
            async def declare_queue(self, name, durable=True):
                return _FakeQueue([incoming_msg])

        consume_channel = _FakeConsumeChannel()

        def _get_consume_channel():
            return consume_channel

        monkeypatch.setattr(RabbitMQ, "get_channel", _get_consume_channel)

        observed_worker_trace_ids = []

        async def _worker_cb(payload):
            observed_worker_trace_ids.append(
                trace.get_current_span().get_span_context().trace_id
            )
            return True

        await RabbitMQ.consume("devflow_notifications", _worker_cb)
        assert observed_worker_trace_ids == [root_trace_id]

        spans = exporter.get_finished_spans()
        span_names = {s.name for s in spans}
        assert "POST /api/v1/auth/login" in span_names
        assert any("SELECT" in s.name.upper() for s in spans)
        assert "rabbitmq.publish devflow_notifications" in span_names
        assert "rabbitmq.consume devflow_notifications" in span_names

        http_span = next(s for s in spans if s.name == "POST /api/v1/auth/login")
        sql_span = next(s for s in spans if "SELECT" in s.name.upper())
        assert sql_span.context.trace_id == http_span.context.trace_id

        pub_span = next(
            s for s in spans if s.name == "rabbitmq.publish devflow_notifications"
        )
        con_span = next(
            s for s in spans if s.name == "rabbitmq.consume devflow_notifications"
        )
        assert pub_span.context.trace_id == root_trace_id
        assert con_span.context.trace_id == root_trace_id
        assert con_span.parent is not None
        assert con_span.parent.span_id == pub_span.context.span_id
    finally:
        exporter.clear()


def test_json_formatter_includes_active_trace_and_span_ids():
    provider = setup_tracing(service_name="devflow-api")
    assert provider is not None

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter(service="devflow-api", environment="production"))
    handler.addFilter(RequestIdFilter())

    test_logger = logging.getLogger("tests.infra.trace_logging")
    test_logger.handlers.clear()
    test_logger.addHandler(handler)
    test_logger.setLevel(logging.INFO)
    test_logger.propagate = False

    tracer = trace.get_tracer(__name__)
    try:
        with tracer.start_as_current_span("trace.log.test") as span:
            ctx = span.get_span_context()
            test_logger.info("inside traced span")
    finally:
        test_logger.handlers.clear()

    parsed = json.loads(stream.getvalue().strip())
    assert parsed["trace_id"] == f"{ctx.trace_id:032x}"
    assert parsed["span_id"] == f"{ctx.span_id:016x}"


def test_normalize_otlp_traces_endpoint():
    from app.tracing import _normalize_otlp_traces_endpoint

    assert (
        _normalize_otlp_traces_endpoint("http://jaeger:4318")
        == "http://jaeger:4318/v1/traces"
    )
    assert (
        _normalize_otlp_traces_endpoint("http://jaeger:4318/")
        == "http://jaeger:4318/v1/traces"
    )
    assert (
        _normalize_otlp_traces_endpoint("http://jaeger:4318/v1/traces")
        == "http://jaeger:4318/v1/traces"
    )
