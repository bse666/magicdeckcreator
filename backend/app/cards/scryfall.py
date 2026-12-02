"""Import card images and prices from Scryfall bulk data (https://scryfall.com/docs/api/bulk-data).

Scryfall asks API clients to send a User-Agent and an Accept header and to
use bulk files instead of many single requests; images are linked from
Scryfall's image servers, not copied.
"""

import gzip
import json
import logging
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import ijson  # type: ignore[import-untyped]
from sqlalchemy import String, all_, bindparam, delete, select
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.importer import ImportResult, _user_agent
from app.cards.models import DataImport, ScryfallCard
from app.config import Settings

logger = logging.getLogger(__name__)

SOURCE = "scryfall"
BATCH_SIZE = 1000


def scryfall_row(card: dict[str, Any]) -> dict[str, Any] | None:
    """Pick the image and price fields of one Scryfall card object."""
    oracle_id = card.get("oracle_id")
    faces = card.get("card_faces") or []
    if not oracle_id and faces:
        oracle_id = faces[0].get("oracle_id")
    if not oracle_id:
        return None
    images = card.get("image_uris") or (faces[0].get("image_uris") if faces else None) or {}
    back = faces[1].get("image_uris") if len(faces) > 1 and not card.get("image_uris") else None
    prices = card.get("prices") or {}
    return {
        "oracle_id": str(oracle_id),
        "scryfall_uri": card.get("scryfall_uri"),
        "image_small": images.get("small"),
        "image_normal": images.get("normal"),
        "image_art_crop": images.get("art_crop"),
        "back_image_normal": (back or {}).get("normal"),
        "price_usd": prices.get("usd"),
        "price_eur": prices.get("eur"),
        "price_tix": prices.get("tix"),
    }


def _cards(path: Path) -> Iterator[dict[str, Any]]:
    """Card objects from a JSON array or JSON Lines file, optionally gzip-compressed."""
    with path.open("rb") as probe:
        compressed = probe.read(2) == b"\x1f\x8b"
    opener = gzip.open if compressed else open
    lines = path.name.removesuffix(".gz").endswith(".jsonl")
    with opener(path, "rb") as f:
        if lines:
            for line in f:
                if line.strip():
                    yield json.loads(line)
        else:
            yield from ijson.items(f, "item", use_float=True)


def iter_rows(path: Path) -> Iterator[dict[str, Any]]:
    for card in _cards(path):
        row = scryfall_row(card)
        if row is not None:
            yield row


async def latest_scryfall_import(session: AsyncSession) -> DataImport | None:
    result = await session.execute(
        select(DataImport)
        .where(DataImport.source == SOURCE)
        .order_by(DataImport.imported_at.desc(), DataImport.id.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _upsert(session: AsyncSession, rows: list[dict[str, Any]]) -> None:
    statement = insert(ScryfallCard).values(rows)
    updates = {
        c.name: statement.excluded[c.name]
        for c in ScryfallCard.__table__.columns
        if c.name != "oracle_id"
    }
    await session.execute(
        statement.on_conflict_do_update(index_elements=["oracle_id"], set_=updates)
    )


async def load_scryfall_file(
    sessionmaker: async_sessionmaker[AsyncSession], path: Path, version: str
) -> ImportResult:
    ids: list[str] = []
    async with sessionmaker() as session, session.begin():
        batch: dict[str, dict[str, Any]] = {}
        for row in iter_rows(path):
            if row["oracle_id"] in batch:
                continue
            batch[row["oracle_id"]] = row
            ids.append(row["oracle_id"])
            if len(batch) >= BATCH_SIZE:
                await _upsert(session, list(batch.values()))
                batch = {}
        if batch:
            await _upsert(session, list(batch.values()))
        seen = bindparam("seen_ids", ids, type_=ARRAY(String))
        await session.execute(delete(ScryfallCard).where(ScryfallCard.oracle_id != all_(seen)))
        session.add(
            DataImport(source=SOURCE, version=version, data_date=version[:10], card_count=len(ids))
        )
    logger.info("Imported images and prices for %d cards from Scryfall", len(ids))
    return ImportResult(skipped=False, version=version, card_count=len(ids))


async def fetch_bulk_info(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    """Metadata of the oracle cards bulk file (from its own URL or the bulk data list)."""
    response = await client.get(url)
    response.raise_for_status()
    info: dict[str, Any] = response.json()
    if "updated_at" in info and ("download_uri" in info or "jsonl_download_uri" in info):
        return info
    entries = info.get("data")
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("type") == "oracle_cards":
                return entry
    raise ValueError(f"Unexpected Scryfall bulk data response with keys {sorted(info)}")


async def run_scryfall_import(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    force: bool = False,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ImportResult:
    """Download Scryfall's oracle card bulk file unless the stored version is current."""
    headers = {"User-Agent": _user_agent(settings), "Accept": "application/json"}
    timeout = httpx.Timeout(30.0, read=300.0)
    async with httpx.AsyncClient(
        headers=headers, timeout=timeout, follow_redirects=True, transport=transport
    ) as client:
        info = await fetch_bulk_info(client, settings.scryfall_bulk_url)
        version = str(info["updated_at"])
        download_uri = str(info.get("jsonl_download_uri") or info["download_uri"])
        async with sessionmaker() as session:
            current = await latest_scryfall_import(session)
        if not force and current is not None and current.version == version:
            logger.info("Scryfall data %s already imported, skipping", version)
            return ImportResult(skipped=True, version=version)
        with tempfile.TemporaryDirectory(prefix="mdc-scryfall-") as tmp:
            path = Path(tmp) / Path(download_uri.split("?")[0]).name
            logger.info("Downloading %s", download_uri)
            async with client.stream("GET", download_uri) as response:
                response.raise_for_status()
                with path.open("wb") as f:
                    # Raw bytes: keep the file exactly as served (it is gzip itself).
                    async for chunk in response.aiter_raw():
                        f.write(chunk)
            return await load_scryfall_file(sessionmaker, path, version)
