from typing import Any

from opentelemetry import context as otel_context
from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, StatusCode
from sqlalchemy import event
from sqlalchemy.engine import Engine


class _TracingState:
    def __init__(self) -> None:
        self.provider: TracerProvider | None = None
        self.otlp_configured: bool = False
        self.sqlalchemy_instrumented: bool = False


_state = _TracingState()


def _register_sqlalchemy_tracing() -> None:
    """Attach OpenTelemetry cursor listeners on SQLAlchemy's Engine class.

    Works across all SQLAlchemy 2.x versions (including 2.1.x) and instruments
    both application and test engines created before or after setup_tracing().
    """

    @event.listens_for(Engine, "before_cursor_execute")
    def _before_cursor_execute(
        conn, cursor, statement, parameters, context, executemany
    ):
        tracer = trace.get_tracer(__name__)
        cleaned = statement.lstrip() if statement else ""
        operation = cleaned.split(None, 1)[0].upper() if cleaned else "SQL"
        db_name = conn.engine.url.database or conn.engine.dialect.name
        span = tracer.start_span(
            f"{operation} {db_name}",
            kind=SpanKind.CLIENT,
        )
        span.set_attribute("db.system", conn.engine.dialect.name)
        span.set_attribute("db.name", db_name)
        span.set_attribute("db.statement", statement)
        token = otel_context.attach(trace.set_span_in_context(span))
        conn.info.setdefault("_otel_spans", []).append((span, token))

    @event.listens_for(Engine, "after_cursor_execute")
    def _after_cursor_execute(
        conn, cursor, statement, parameters, context, executemany
    ):
        stack = conn.info.get("_otel_spans")
        if stack:
            span, token = stack.pop()
            otel_context.detach(token)
            span.end()

    @event.listens_for(Engine, "handle_error")
    def _handle_error(exception_context):
        conn = exception_context.connection
        if conn is None:
            return
        stack = conn.info.get("_otel_spans")
        if stack:
            span, token = stack.pop()
            span.record_exception(exception_context.original_exception)
            span.set_status(
                StatusCode.ERROR,
                str(exception_context.original_exception),
            )
            otel_context.detach(token)
            span.end()


def _normalize_otlp_traces_endpoint(endpoint: str) -> str:
    """ "Append /v1/traces when an OTLP/HTTP base URL is provided."""
    stripped = endpoint.rstrip("/")
    if stripped.endswith("/v1/traces"):
        return stripped
    return f"{stripped}/v1/traces"


def setup_tracing(
    *,
    service_name: str,
    environment: str = "development",
    app: Any = None,
    db_engine: Any = None,
    otel_enabled: bool = True,
    otlp_endpoint: str | None = None,
) -> TracerProvider | None:
    """Initialize OpenTelemetry tracing and instrument FastAPI/SQLAlchemy."""
    if not otel_enabled:
        return None

    if _state.provider is None:
        current = trace.get_tracer_provider()
        if isinstance(current, TracerProvider):
            _state.provider = current
        else:
            resource = Resource.create(
                {
                    "service.name": service_name,
                    "deployment.environment": environment,
                }
            )
            _state.provider = TracerProvider(resource=resource)
            trace.set_tracer_provider(_state.provider)

    if otlp_endpoint and not _state.otlp_configured:
        exporter = OTLPSpanExporter(
            endpoint=_normalize_otlp_traces_endpoint(otlp_endpoint)
        )
        _state.provider.add_span_processor(BatchSpanProcessor(exporter))
        _state.otlp_configured = True

    if app is not None and not getattr(app, "_is_instrumented_by_opentelemetry", False):
        FastAPIInstrumentor.instrument_app(
            app,
            tracer_provider=_state.provider,
            excluded_urls="health/live,health/ready,metrics",
        )

    if db_engine is not None and not _state.sqlalchemy_instrumented:
        _register_sqlalchemy_tracing()
        _state.sqlalchemy_instrumented = True

    return _state.provider


def inject_trace_context(headers: dict[str, Any] | None = None) -> dict[str, Any]:
    """Inject W3C trace context (traceparent/tracestate) into carrier dict."""
    target = dict(headers) if headers else {}
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    target.update(carrier)
    return target


def extract_trace_context(headers: dict[str, Any] | None) -> Any:
    """Extract W3C trace context from AMQP/message headers."""
    if not headers:
        return propagate.extract({})
    carrier: dict[str, str] = {}
    for key, value in headers.items():
        if isinstance(value, bytes):
            carrier[str(key)] = value.decode("utf-8", errors="ignore")
        elif value is not None:
            carrier[str(key)] = str(value)
    return propagate.extract(carrier)


def get_current_trace_ids() -> tuple[str | None, str | None]:
    """Return hex (trace_id, span_id) for the active span, or (None, None)."""
    span = trace.get_current_span()
    ctx = span.get_span_context() if span is not None else None
    if ctx is not None and ctx.is_valid:
        return f"{ctx.trace_id:032x}", f"{ctx.span_id:016x}"
    return None, None
