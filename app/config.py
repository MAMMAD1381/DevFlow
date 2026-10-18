# app/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    environment: str = "development" 
    database_url: str = "sqlite+aiosqlite:///./app.db"
    secret_key: str
    access_token_expire_minutes: int = 30

settings = Settings()
