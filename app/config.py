# app/config.py
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    environment: Literal["development", "production"] = "development" 
    database_url: str = "sqlite+aiosqlite:///./app.db"
    secret_key: str
    access_token_expire_minutes: int = 30

settings = Settings()
