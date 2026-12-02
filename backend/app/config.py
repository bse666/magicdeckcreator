"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MagicDeckCreator"
    app_version: str = "0.2.0"
    project_url: str = "https://github.com/bse666/magicdeckcreator"
    database_url: str = "postgresql+asyncpg://mdc:mdc@localhost:5432/mdc"
    secret_key: str = "change-me"
    anthropic_api_key: str | None = None
    mcp_token: str | None = None
    static_dir: Path = Path(__file__).resolve().parent.parent / "static"

    mtgjson_base_url: str = "https://mtgjson.com/api/v5"
    # Check for new card data this often; 0 disables automatic imports.
    card_refresh_hours: float = 24


@lru_cache
def get_settings() -> Settings:
    return Settings()
