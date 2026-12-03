import asyncio
import os
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.image_cache import LAYOUT, ImageCache, ImageFetchError
from app.cards.importer import load_file
from app.cards.scryfall import run_scryfall_import
from app.config import Settings, get_settings
from app.db import get_session
from app.main import create_app
from tests.test_scryfall import FIXTURES, transport

pytestmark = pytest.mark.anyio

JPEG = b"\xff\xd8\xff" + b"x" * 1000
URL = "https://cards.scryfall.io/normal/front/a/b/bolt.jpg?1"


def image_transport(
    calls: list[str], status: int = 200, media: str = "image/jpeg"
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        assert request.headers["user-agent"].startswith("MagicDeckCreator/")
        return httpx.Response(status, content=JPEG, headers={"content-type": media})

    return httpx.MockTransport(handler)


def cache(tmp_path: Path, calls: list[str], **options: object) -> ImageCache:
    values: dict[str, object] = {
        "max_bytes": 0,
        "max_age_days": 0,
        "user_agent": "MagicDeckCreator/test",
        "pause": 0,
        "transport": image_transport(calls),
    }
    values.update(options)
    return ImageCache(tmp_path, **values)  # type: ignore[arg-type]


async def test_fetches_once_and_reuses_the_file(tmp_path: Path) -> None:
    calls: list[str] = []
    images = cache(tmp_path, calls)
    first, second = await asyncio.gather(images.get(URL), images.get(URL))
    assert first == second
    assert first.path.read_bytes() == JPEG
    assert first.path.is_relative_to(tmp_path / LAYOUT)
    assert first.media_type == "image/jpeg"
    # A new cache object on the same folder (restart or update) still finds the file.
    again = cache(tmp_path, calls)
    assert (await again.get(URL)).path == first.path
    assert calls == [URL]
    assert again.usage() == (1, len(JPEG))
    await images.close()


async def test_rejects_other_hosts_and_remembers_failures(tmp_path: Path) -> None:
    calls: list[str] = []
    images = cache(tmp_path, calls, transport=image_transport(calls, media="text/html"))
    with pytest.raises(ImageFetchError):
        await images.get("https://example.com/x.jpg")
    with pytest.raises(ImageFetchError):
        await images.get("http://cards.scryfall.io/x.jpg")
    for _ in range(2):
        with pytest.raises(ImageFetchError):
            await images.get(URL)
    assert calls == [URL]
    assert images.usage() == (0, 0)


async def test_prune_by_size_and_age(tmp_path: Path) -> None:
    calls: list[str] = []
    images = cache(tmp_path, calls, max_bytes=2500)
    paths = [(await images.get(f"{URL}{n}")).path for n in range(3)]
    now = time.time()
    for age, path in zip((300, 200, 100), paths, strict=True):
        os.utime(path, (now - age, now - age))
    assert images.prune() == 1
    assert [p.exists() for p in paths] == [False, True, True]

    images.max_bytes = 0
    images.max_age = 150
    assert images.prune() == 1
    assert [p.exists() for p in paths] == [False, False, True]


def test_disabled_when_folder_is_not_writable(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("")
    images = ImageCache(blocker, max_bytes=0, max_age_days=0, user_agent="x")
    assert not images.enabled
    assert images.prune() == 0


@pytest.fixture
def cached_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("IMAGE_CACHE", "true")
    monkeypatch.setenv("IMAGE_CACHE_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


@pytest.fixture
async def client(
    cached_app: Path, sessionmaker: async_sessionmaker[AsyncSession]
) -> AsyncIterator[TestClient]:
    await load_file(sessionmaker, FIXTURES / "AtomicCards.sample.json")
    await run_scryfall_import(sessionmaker, Settings(), transport=transport("v1", []))
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client


async def test_api_serves_images_from_the_cache(
    client: TestClient, cached_app: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert client.get("/api/health").json()["image_cache"] is True
    body = client.get("/api/cards/images", params={"names": "Lightning Bolt"}).json()
    link = body["Lightning Bolt"]["normal"]
    assert link.startswith("/api/cards/images/") and link.endswith("/normal")

    calls: list[str] = []
    images: ImageCache = client.app.state.image_cache  # type: ignore[attr-defined]
    monkeypatch.setattr(images, "transport", image_transport(calls))
    monkeypatch.setattr(images, "pause", 0)
    response = client.get(link)
    assert response.status_code == 200
    assert response.content == JPEG
    assert response.headers["content-type"] == "image/jpeg"
    assert "max-age" in response.headers["cache-control"]
    assert client.get(link).content == JPEG
    assert len(calls) == 1 and calls[0].startswith("https://cards.scryfall.io/")
    assert list((cached_app / LAYOUT).glob("*/*.jpg"))

    oracle_id = link.split("/")[4]
    assert client.get(f"/api/cards/images/{oracle_id}/back").status_code == 404
    assert client.get("/api/cards/images/not-an-id/normal").status_code == 422
