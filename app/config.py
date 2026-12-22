from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_LENGTH = 32
_PLACEHOLDER_EXACT = {
    "secret",
    "secret_key",
    "changeme",
    "change-me",
    "placeholder",
    "devflow",
    "password",
}
_PLACEHOLDER_PREFIXES = (
    "change-me",
    "changeme",
    "replace-me",
    "your-",
    "long_ass_",
    "example",
)


def _check_secret_value(name: str, value: str | None) -> str | None:
    if value is None or not value.strip():
        return f"{name} must not be empty"
    trimmed = value.strip()
    lowered = trimmed.lower()
    if len(trimmed) < MIN_SECRET_LENGTH:
        return f"{name} must be at least {MIN_SECRET_LENGTH} characters"
    if lowered in _PLACEHOLDER_EXACT or lowered.startswith(_PLACEHOLDER_PREFIXES):
        return f"{name} must not use a placeholder value"
    if len(set(trimmed)) < 6:
        return f"{name} has insufficient character variety"
    return None


def find_secret_issues(cfg: Settings) -> list[str]:
    issues: list[str] = []
    for name, value in (
        ("SECRET_KEY", cfg.secret_key),
        ("HEALTH_CHECK_SECRET", cfg.health_check_secret),
        ("METRICS_SECRET", cfg.metrics_secret),
    ):
        issue = _check_secret_value(name, value)
        if issue is not None:
            issues.append(issue)
    return issues


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.seeder"),
        extra="ignore",
    )

    environment: Literal["development", "production"] = "development"
    debug: bool = False
    database_url: str = "postgresql+asyncpg://devflow:devflow@127.0.0.1:5432/devflow"
    secret_key: str
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    health_check_secret: str
    metrics_secret: str | None = None
    max_request_body_size: int = 1_048_576

    # DB configs
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800

    # websocket configs
    ping_interval: float = 30
    pong_timeout: float = 10
    ws_auth_timeout: float = 5.0
    ws_max_connections_per_user: int = 5

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_fail_open: bool = True
    rate_limit_auth_requests: int = 5  # per minute
    rate_limit_auth_window: int = 60  # seconds
    rate_limit_api_requests: int = 60  # per minute
    rate_limit_api_window: int = 60  # seconds
    rate_limit_ws_requests: int = 10  # per minute
    rate_limit_ws_window: int = 60  # seconds

    # Reverse proxy trust (comma-separated IPs or CIDRs)
    trusted_proxies: str = "127.0.0.1/32,172.16.0.0/12"

    # Redis (shared state for rate limiting across instances)
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    cors_origins: str

    sentry_dsn: str | None = None

    # Backup
    backup_enabled: bool = False
    backup_dir: str = "./backups"
    backup_retention_count: int = 5

    # Admin seeder
    seeder_admin_email: str | None = None
    seeder_admin_username: str | None = None
    seeder_admin_password: str | None = None

    # Rabbit MQ
    rabbitmq_host: str = "rabbitmq"
    rabbitmq_port: int = 5672
    rabbitmq_user: str = "devflow"
    rabbitmq_password: str = "devflow"

    # Email / SMTP
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str = "noreply@devflow.local"
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout: int = 10

    # OpenTelemetry tracing
    otel_enabled: bool = True
    otel_exporter_otlp_endpoint: str | None = None

    # Pyroscope continuous profiling
    pyroscope_server_address: str | None = None

    # OTP verification
    otp_expire_minutes: int = 15
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60

    # SMS / Phone verification
    sms_provider: Literal["mailpit", "melipayamak"] = "mailpit"
    melipayamak_username: str | None = None
    melipayamak_password: str | None = None
    melipayamak_api_url: str = (
        "https://rest.payamak-panel.com/api/SendSMS/BaseServiceNumber"
    )
    melipayamak_body_id: int | None = None
    melipayamak_timeout: int = 10
    sms_rate_limit_per_user: int = 5
    sms_rate_limit_per_phone: int = 5
    sms_rate_limit_window: int = 3600

    # Google OAuth / OIDC
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str = "http://localhost/api/v1/auth/google/callback"
    frontend_url: str = "http://localhost"
    oauth_state_ttl_seconds: int = 600
    oauth_exchange_code_ttl_seconds: int = 60

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> Settings:
        if self.environment == "production":
            issues = find_secret_issues(self)
            if issues:
                raise ValueError(
                    "Invalid secrets for production environment: " + "; ".join(issues)
                )
        return self


settings = Settings()


def sanitize_database_url(database_url: str) -> str:
    """Return a copy of database_url with the password (if any) removed.

    Prevents credentials from leaking into logs. Returns the input unchanged
    if no userinfo/password is present.
    """
    from urllib.parse import urlparse, urlunparse

    parsed = urlparse(database_url)
    if parsed.password is None:
        return database_url
    netloc = parsed.hostname or ""
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    sanitized = parsed._replace(netloc=netloc)
    return urlunparse(sanitized)
