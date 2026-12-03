"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MagicDeckCreator"
    app_version: str = "0.18.0"
    project_url: str = "https://github.com/bse666/magicdeckcreator"
    database_url: str = "postgresql+asyncpg://mdc:mdc@localhost:5432/mdc"
    secret_key: str = "change-me"
    # Open games without activity for this many days are deleted (decks stay).
    game_expiry_days: float = 30
    # Optional Claude assistant: off unless an API key is set.
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"
    # Paid Claude requests allowed per client address and hour.
    assistant_requests_per_hour: int = 30
    mcp_token: str | None = None
    static_dir: Path = Path(__file__).resolve().parent.parent / "static"

    mtgjson_base_url: str = "https://mtgjson.com/api/v5"
    # Card images and prices; set SCRYFALL_IMPORT=false to skip.
    scryfall_import: bool = True
    # Jumpstart pack lists from MTGJSON deck data; set JUMPSTART_IMPORT=false to skip.
    jumpstart_import: bool = True
    # Keep card images on local disk (a Docker volume) instead of linking to Scryfall.
    image_cache: bool = True
    image_cache_dir: Path = Path(__file__).resolve().parent.parent / "image-cache"
    # Size limit in MB (least recently used images go first); 0 means no limit.
    image_cache_max_mb: int = 4096
    # Delete images not requested for this many days; 0 keeps them.
    image_cache_max_age_days: float = 0
    scryfall_bulk_url: str = "https://api.scryfall.com/bulk-data/oracle-cards"
    # Import card data when the app starts (skipped if the stored version is current).
    card_import_on_start: bool = True
    # Then check for new card data every this many days; 0 disables periodic checks.
    card_refresh_days: float = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
