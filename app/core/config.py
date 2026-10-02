"""Application settings, loaded from the environment.

Every tunable lives here so nothing else reads ``os.environ`` directly.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENVIRONMENT = Literal["development", "test", "production"]


class Settings(BaseSettings):
    """Runtime configuration.

    Values come from the environment or a local ``.env`` file. See
    ``.env.example`` for the full list.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- app -----------------------------------------------------------
    app_name: str = "devflow"
    environment: ENVIRONMENT = "development"
    debug: bool = False
    log_level: str = "INFO"

    # --- database ------------------------------------------------------
    database_url: str = "sqlite+aiosqlite:///./app.db"
    # Log every SQL statement. Noisy and slow: development only.
    sql_echo: bool = False

    # --- security ------------------------------------------------------
    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # --- cors ----------------------------------------------------------
    cors_origins: list[str] = Field(default_factory=list)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Allow ``CORS_ORIGINS=a,b`` as well as a JSON list."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @field_validator("secret_key")
    @classmethod
    def _reject_placeholder_key(cls, value: str) -> str:
        """Refuse a weak key so a misconfigured deploy fails loudly."""
        if len(value) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        return value

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    """Cached so the ``.env`` file is parsed once, not per request."""
    # secret_key has no default on purpose: the app must fail fast at import
    # rather than boot with a guessable signing key. The pydantic mypy plugin
    # teaches mypy that Settings sources its values from the environment.
    return Settings()


settings = get_settings()
