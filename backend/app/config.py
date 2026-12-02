"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MagicDeckCreator"
    app_version: str = "0.1.0"
    database_url: str = "postgresql+asyncpg://mdc:mdc@localhost:5432/mdc"
    secret_key: str = "change-me"
    anthropic_api_key: str | None = None
    mcp_token: str | None = None
    static_dir: Path = Path(__file__).resolve().parent.parent / "static"


@lru_cache
def get_settings() -> Settings:
    return Settings()
