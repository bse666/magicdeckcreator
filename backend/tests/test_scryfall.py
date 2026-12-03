import json
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.importer import load_file
from app.cards.scryfall import iter_rows, run_scryfall_import, scryfall_row
from app.config import Settings
from app.db import get_session
from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = FIXTURES / "scryfall-oracle-cards.sample.json"


def test_reads_gzipped_json_lines(tmp_path: Path) -> None:
    import gzip

    cards = json.loads(SAMPLE.read_text())
    target = tmp_path / "oracle-cards.jsonl.gz"
    with gzip.open(target, "wt", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(c) for c in cards) + "\n")
    assert [r["oracle_id"] for r in iter_rows(target)] == [
        r["oracle_id"] for r in iter_rows(SAMPLE)
    ]


def test_rows_use_front_face_images_and_skip_cards_without_oracle_id() -> None:
    rows = list(iter_rows(SAMPLE))
    assert [r["oracle_id"][:8] for r in rows] == ["4457ed35", "e9a3f8b2"]
    delver = rows[1]
    assert delver["image_normal"].endswith("front/d/e/delver.jpg")
    assert delver["back_image_normal"].endswith("back/d/e/delver.jpg")
    assert delver["price_eur"] is None
    assert scryfall_row({"name": "x"}) is None


pytestmark = pytest.mark.anyio


def transport(version: str, calls: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        assert request.headers["accept"] == "application/json"
        assert request.headers["user-agent"].startswith("MagicDeckCreator/")
        if request.url.path == "/bulk-data/oracle-cards":
            return httpx.Response(
                200,
                json={
                    "updated_at": version,
                    "jsonl_download_uri": "https://data.example/oracle.jsonl.gz",
                },
            )
        import gzip

        lines = "\n".join(json.dumps(c) for c in json.loads(SAMPLE.read_text()))
        return httpx.Response(200, stream=httpx.ByteStream(gzip.compress(lines.encode())))

    return httpx.MockTransport(handler)


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    await load_file(sessionmaker, FIXTURES / "AtomicCards.sample.json")
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client


async def test_import_and_images_endpoint(
    client: TestClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    settings = Settings()
    calls: list[str] = []
    first = await run_scryfall_import(
        sessionmaker, settings, transport=transport("2026-12-02T09:00:00+00:00", calls)
    )
    assert (first.skipped, first.card_count) == (False, 2)
    again = await run_scryfall_import(
        sessionmaker, settings, transport=transport("2026-12-02T09:00:00+00:00", calls)
    )
    assert again.skipped
    assert calls == ["/bulk-data/oracle-cards", "/oracle.jsonl.gz", "/bulk-data/oracle-cards"]

    response = client.get(
        "/api/cards/images",
        params=[
            ("names", "Lightning Bolt"),
            ("names", "Delver of Secrets // Insectile Aberration"),
            ("names", "Shivan Dragon"),
        ],
    )
    body = response.json()
    assert set(body) == {"Lightning Bolt", "Delver of Secrets // Insectile Aberration"}
    assert body["Lightning Bolt"]["usd"] == "1.50"
    assert json.dumps(body).count("cards.scryfall.io") == 5


async def test_images_endpoint_returns_local_names(client: TestClient) -> None:
    body = client.get(
        "/api/cards/images", params=[("names", "Lightning Bolt"), ("lang", "de-DE")]
    ).json()
    # No Scryfall data imported here: only the German name is known.
    assert body["Lightning Bolt"]["local_name"] == "Blitzschlag"
    assert body["Lightning Bolt"]["normal"] is None
    assert client.get("/api/cards/images", params={"names": "Lightning Bolt"}).json() == {}
