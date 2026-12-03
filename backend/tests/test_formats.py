from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.importer import load_file
from app.db import get_session
from app.formats.rules import load_catalog
from app.main import create_app

FIXTURE = Path(__file__).parent / "fixtures" / "AtomicCards.sample.json"


def test_catalog_has_sixty_card_formats_and_commander() -> None:
    catalog = load_catalog()
    ids = [f.id for f in catalog.formats]
    assert ids == ["standard", "pioneer", "modern", "legacy", "vintage", "pauper", "commander"]
    sixty = [f for f in catalog.formats if not f.commander]
    assert all(f.min_main_deck == 60 and f.max_sideboard == 15 for f in sixty)
    commander = catalog.formats[-1]
    assert (commander.min_main_deck, commander.max_sideboard, commander.max_copies) == (100, 0, 1)
    assert catalog.tournament_rules_url.startswith("https://magic.wizards.com/")
    assert next(f for f in catalog.formats if f.id == "pauper").rarity == "common"


@pytest.mark.anyio
async def test_format_api_lists_banned_and_restricted(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await load_file(sessionmaker, FIXTURE)
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as client:
        formats = client.get("/api/formats").json()
        modern = next(f for f in formats["formats"] if f["id"] == "modern")
        assert modern["banned"] == ["Shivan Dragon"]
        assert modern["legal_card_count"] == 3

        vintage = client.get("/api/formats/vintage").json()
        assert vintage["restricted"] == ["Fire // Ice"]
        assert client.get("/api/formats/unknown").status_code == 404
