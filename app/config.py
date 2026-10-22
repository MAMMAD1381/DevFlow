# app/config.py
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    environment: Literal["development", "production"] = "development" 
    database_url: str = "sqlite+aiosqlite:///./app.db"
    secret_key: str
    access_token_expire_minutes: int = 30

    # DB configs
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800

settings = Settings()
