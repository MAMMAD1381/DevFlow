from prometheus_client import Counter, Gauge, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["route", "method", "status"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["route", "method"],
)

DB_POOL_CHECKEDOUT = Gauge(
    "db_pool_checkedout",
    "Database connections checked out from pool",
)

DB_POOL_SIZE = Gauge(
    "db_pool_size",
    "Database pool size",
)

DB_POOL_MAX_OVERFLOW = Gauge(
    "db_pool_max_overflow",
    "Database pool max overflow connections",
)


def metrics_output() -> bytes:
    return generate_latest()
