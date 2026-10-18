# app/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    environment: Literal["development", "production"] = "development" 
    database_url: str = "sqlite+aiosqlite:///./app.db"
    secret_key: str
    access_token_expire_minutes: int = 30

settings = Settings()
