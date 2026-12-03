from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.models import Card
from app.config import get_settings
from app.db import get_session
from app.main import create_app
from app.themes.index import reset_card_index
from tests.test_builder import pool_specs

pytestmark = pytest.mark.anyio

INDEX = (
    '<!doctype html><html><head><meta charset="UTF-8" />'
    "<title>MagicDeckCreator</title></head><body><div id=root></div></body></html>"
)


@pytest.fixture
async def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[TestClient]:
    (tmp_path / "index.html").write_text(INDEX)
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    get_settings.cache_clear()
    reset_card_index()
    async with sessionmaker() as session:
        for values in pool_specs():
            values = {k: v for k, v in values.items() if k != "scryfall_oracle_id"}
            session.add(Card(layout="normal", **values))
        await session.commit()
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    reset_card_index()


async def test_deck_links_have_preview_tags(client: TestClient) -> None:
    created = client.post(
        "/api/decks",
        json={
            "name": "Goblins <&> Friends",
            "format": "modern",
            "decklist": "4 Goblin Lord\n4 Goblin 0\n20 Mountain\n",
        },
    ).json()
    page = client.get(f"/decks/{created['id']}")
    assert page.status_code == 200
    text = page.text
    assert "<title>Goblins &lt;&amp;&gt; Friends · MagicDeckCreator</title>" in text
    assert '<meta property="og:title" content="Goblins &lt;&amp;&gt; Friends" />' in text
    assert (
        '<meta property="og:description" content="Modern deck, 28 cards: Goblin 0, Goblin Lord" />'
        in text
    )
    assert '<meta name="twitter:card" content="summary" />' in text
    assert "<div id=root></div>" in text

    for path in ("/decks/new", "/decks/00000000-0000-0000-0000-000000000000", "/jumpstart"):
        other = client.get(path)
        assert other.status_code == 200
        assert "og:title" not in other.text and "<div id=root>" in other.text
