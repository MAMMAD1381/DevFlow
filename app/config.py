# app/config.py
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", ".env.seeder"))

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
    ping_interval: int = 30
    pong_timeout: int = 10

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_fail_open: bool = True
    rate_limit_auth_requests: int = 5      # per minute
    rate_limit_auth_window: int = 60       # seconds
    rate_limit_api_requests: int = 60      # per minute
    rate_limit_api_window: int = 60        # seconds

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
    rabbitmq_host: str = 'rabbitmq'
    rabbitmq_port: int = 5672
    rabbitmq_user: str = 'devflow'
    rabbitmq_password: str = 'devflow'

    # Email / SMTP
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str = "noreply@devflow.local"
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout: int = 10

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
    netloc = parsed.hostname
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    sanitized = parsed._replace(netloc=netloc)
    return urlunparse(sanitized)
