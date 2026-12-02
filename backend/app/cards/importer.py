"""Import card data from MTGJSON (https://mtgjson.com).

The AtomicCards file is streamed from disk with ijson, so the full JSON
document never has to fit in memory.
"""

import gzip
import logging
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, cast

import httpx
import ijson  # type: ignore[import-untyped]
from sqlalchemy import String, all_, bindparam, delete, select
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.models import Card, DataImport
from app.cards.transform import card_row
from app.config import Settings

logger = logging.getLogger(__name__)

SOURCE = "mtgjson"
BATCH_SIZE = 500


@dataclass(frozen=True)
class ImportResult:
    skipped: bool
    version: str
    card_count: int = 0


def _user_agent(settings: Settings) -> str:
    return f"MagicDeckCreator/{settings.app_version} (+{settings.project_url})"


def _open(path: Path) -> IO[bytes]:
    if path.suffix == ".gz":
        return cast(IO[bytes], gzip.open(path, "rb"))
    return path.open("rb")


def read_meta(path: Path) -> dict[str, Any]:
    with _open(path) as f:
        for meta in ijson.items(f, "meta"):
            return dict(meta)
    raise ValueError(f"{path} has no meta object")


def iter_cards(path: Path) -> Iterator[dict[str, Any]]:
    with _open(path) as f:
        for name, entries in ijson.kvitems(f, "data", use_float=True):
            yield card_row(name, entries)


async def latest_import(session: AsyncSession) -> DataImport | None:
    result = await session.execute(
        select(DataImport)
        .where(DataImport.source == SOURCE)
        .order_by(DataImport.imported_at.desc(), DataImport.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def fetch_remote_version(client: httpx.AsyncClient, settings: Settings) -> str:
    response = await client.get(f"{settings.mtgjson_base_url}/Meta.json")
    response.raise_for_status()
    return str(response.json()["data"]["version"])


async def download_atomic_cards(
    client: httpx.AsyncClient, settings: Settings, target_dir: Path
) -> Path:
    target = target_dir / "AtomicCards.json.gz"
    url = f"{settings.mtgjson_base_url}/AtomicCards.json.gz"
    logger.info("Downloading %s", url)
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        with target.open("wb") as f:
            async for chunk in response.aiter_bytes():
                f.write(chunk)
    return target


async def load_file(sessionmaker: async_sessionmaker[AsyncSession], path: Path) -> ImportResult:
    """Replace the card table with the contents of an AtomicCards file."""
    meta = read_meta(path)
    version, data_date = str(meta.get("version", "")), str(meta.get("date", ""))
    names: list[str] = []
    async with sessionmaker() as session, session.begin():
        batch: list[dict[str, Any]] = []
        for row in iter_cards(path):
            batch.append(row)
            names.append(row["name"])
            if len(batch) >= BATCH_SIZE:
                await _upsert(session, batch)
                batch = []
        if batch:
            await _upsert(session, batch)
        # One array parameter instead of one parameter per name (asyncpg caps at 32767).
        seen = bindparam("seen_names", names, type_=ARRAY(String))
        await session.execute(delete(Card).where(Card.name != all_(seen)))
        session.add(
            DataImport(source=SOURCE, version=version, data_date=data_date, card_count=len(names))
        )
    logger.info("Imported %d cards from MTGJSON %s", len(names), version)
    return ImportResult(skipped=False, version=version, card_count=len(names))


async def _upsert(session: AsyncSession, rows: list[dict[str, Any]]) -> None:
    statement = insert(Card).values(rows)
    updates = {
        column.name: statement.excluded[column.name]
        for column in Card.__table__.columns
        if column.name not in ("id", "name")
    }
    await session.execute(statement.on_conflict_do_update(index_elements=["name"], set_=updates))


async def run_import(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    force: bool = False,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ImportResult:
    """Download and import AtomicCards unless the stored version is current."""
    headers = {"User-Agent": _user_agent(settings)}
    timeout = httpx.Timeout(30.0, read=300.0)
    async with httpx.AsyncClient(
        headers=headers, timeout=timeout, follow_redirects=True, transport=transport
    ) as client:
        remote_version = await fetch_remote_version(client, settings)
        async with sessionmaker() as session:
            current = await latest_import(session)
        if not force and current is not None and current.version == remote_version:
            logger.info("MTGJSON %s already imported, skipping", remote_version)
            return ImportResult(skipped=True, version=remote_version)
        with tempfile.TemporaryDirectory(prefix="mdc-mtgjson-") as tmp:
            path = await download_atomic_cards(client, settings, Path(tmp))
            return await load_file(sessionmaker, path)
