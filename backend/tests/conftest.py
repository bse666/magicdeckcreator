"""Shared test fixtures.

Database tests need ``TEST_DATABASE_URL`` (an empty PostgreSQL database the
tests may wipe); they are skipped when it is not set.
"""

import os
from collections.abc import AsyncIterator, Iterator

import pytest

os.environ.setdefault("CARD_IMPORT_ON_START", "false")
os.environ.setdefault("CARD_REFRESH_DAYS", "0")
os.environ.setdefault("GAME_EXPIRY_DAYS", "0")
os.environ.setdefault("IMAGE_CACHE", "false")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool  # noqa: E402


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[str]:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")
    from alembic import command
    from alembic.config import Config

    config = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield TEST_DATABASE_URL


@pytest.fixture
async def sessionmaker(migrated_db: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(migrated_db, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE cards, data_imports, decks, deck_cards, games, players, scryfall_cards,"
                " jumpstart_products, jumpstart_packs, drafts, draft_sets, collections,"
                " collection_cards"
                " RESTART IDENTITY"
            )
        )
    from app.themes.index import reset_card_index

    reset_card_index()
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()
