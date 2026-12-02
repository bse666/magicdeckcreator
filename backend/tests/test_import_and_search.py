import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.importer import load_file
from app.cards.models import Card, DataImport
from app.db import get_session
from app.main import create_app

FIXTURE = Path(__file__).parent / "fixtures" / "AtomicCards.sample.json"

pytestmark = pytest.mark.anyio


async def test_load_file_imports_and_replaces(
    sessionmaker: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    result = await load_file(sessionmaker, FIXTURE)
    assert result.card_count == 4

    # A second import with one card removed and one changed replaces the table.
    data = json.loads(FIXTURE.read_text())
    del data["data"]["Shivan Dragon"]
    data["data"]["Lightning Bolt"][0]["edhrecRank"] = 1
    data["meta"]["version"] = "5.3.0+20261202"
    smaller = tmp_path / "AtomicCards.json"
    smaller.write_text(json.dumps(data))
    await load_file(sessionmaker, smaller)

    async with sessionmaker() as session:
        count = await session.scalar(select(func.count()).select_from(Card))
        bolt = await session.scalar(select(Card).where(Card.name == "Lightning Bolt"))
        imports = await session.scalar(select(func.count()).select_from(DataImport))
    assert count == 3
    assert bolt is not None and bolt.edhrec_rank == 1
    assert imports == 2


async def test_search_is_typo_tolerant(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    await load_file(sessionmaker, FIXTURE)
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as client:
        exact = client.get("/api/cards/search", params={"q": "lightning bolt"}).json()
        assert exact[0]["name"] == "Lightning Bolt"

        typo = client.get("/api/cards/search", params={"q": "lightnig blot"}).json()
        assert [c["name"] for c in typo][:1] == ["Lightning Bolt"]

        partial = client.get("/api/cards/search", params={"q": "delver"}).json()
        assert partial[0]["name"] == "Delver of Secrets // Insectile Aberration"

        status = client.get("/api/cards/status").json()
        assert status["imported"] is True
        assert status["card_count"] == 4


async def test_run_import_downloads_and_skips_current_version(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    import gzip

    import httpx

    from app.cards.importer import run_import
    from app.config import Settings

    version = "5.3.0+20261203"
    data = json.loads(FIXTURE.read_text())
    data["meta"]["version"] = version
    archive = gzip.compress(json.dumps(data).encode())
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        assert request.headers["User-Agent"].startswith("MagicDeckCreator/")
        if request.url.path.endswith("/Meta.json"):
            return httpx.Response(200, json={"data": {"date": "2026-12-03", "version": version}})
        if request.url.path.endswith("/AtomicCards.json.gz"):
            return httpx.Response(200, content=archive)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    settings = Settings(mtgjson_base_url="https://mtgjson.test/api/v5")

    first = await run_import(sessionmaker, settings, transport=transport)
    assert not first.skipped and first.card_count == 4
    second = await run_import(sessionmaker, settings, transport=transport)
    assert second.skipped
    assert requests == ["/api/v5/Meta.json", "/api/v5/AtomicCards.json.gz", "/api/v5/Meta.json"]
