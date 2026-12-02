"""Import Jumpstart pack lists from MTGJSON deck data (https://mtgjson.com).

DeckList.json lists every preconstructed deck; Jumpstart half decks have the
type "Jumpstart". Each pack's card list is a separate small file, so only
packs that are not stored yet are downloaded.
"""

import asyncio
import logging
import re
from datetime import date
from typing import Any
from urllib.parse import quote

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.models import Card, DataImport
from app.config import Settings
from app.jumpstart.models import JumpstartPack, JumpstartProduct

logger = logging.getLogger(__name__)

SOURCE = "mtgjson-jumpstart"
DECK_TYPE = "jumpstart"
CONCURRENCY = 4
WUBRG = "WUBRG"
_NUMBER = re.compile(r"\s*\(?\d+\)?$")


def theme_of(pack_name: str) -> str:
    """The pack's theme without its variant number ("Goblins 2" -> "Goblins")."""
    return _NUMBER.sub("", pack_name).strip() or pack_name


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def jumpstart_entries(deck_list: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        d
        for d in deck_list.get("data", [])
        if str(d.get("type", "")).casefold() == DECK_TYPE and d.get("fileName") and d.get("code")
    ]


def pack_cards(deck: dict[str, Any]) -> list[dict[str, Any]]:
    """Card names and counts of a deck file's main board, merged by name."""
    counts: dict[str, int] = {}
    for card in deck.get("mainBoard", []):
        name = card.get("name")
        if name:
            counts[name] = counts.get(name, 0) + int(card.get("count", 1))
    return [{"name": name, "count": count} for name, count in counts.items()]


async def _get_json(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    response = await client.get(url)
    response.raise_for_status()
    data: dict[str, Any] = response.json()
    return data


async def _colors(session: AsyncSession, names: list[str]) -> list[str]:
    rows = await session.scalars(select(Card.color_identity).where(Card.name.in_(names)))
    found = {c for identity in rows for c in identity}
    return [c for c in WUBRG if c in found]


async def run_jumpstart_import(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    force: bool = False,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Store new Jumpstart packs; returns how many were added."""
    headers = {"User-Agent": f"MagicDeckCreator/{settings.app_version} (+{settings.project_url})"}
    base = settings.mtgjson_base_url
    async with httpx.AsyncClient(
        headers=headers, timeout=httpx.Timeout(30.0), follow_redirects=True, transport=transport
    ) as client:
        deck_list = await _get_json(client, f"{base}/DeckList.json")
        version = str(deck_list.get("meta", {}).get("version", ""))
        async with sessionmaker() as session:
            done = await session.scalar(
                select(DataImport.id).where(
                    DataImport.source == SOURCE, DataImport.version == version
                )
            )
            known = set(await session.scalars(select(JumpstartPack.file_name)))
        if done and not force:
            logger.info("Jumpstart packs of MTGJSON %s already imported, skipping", version)
            return 0
        entries = jumpstart_entries(deck_list)
        missing = [e for e in entries if force or e["fileName"] not in known]
        set_names: dict[str, str] = {}
        if missing:
            sets = await _get_json(client, f"{base}/SetList.json")
            set_names = {s["code"]: s["name"] for s in sets.get("data", []) if "code" in s}

        semaphore = asyncio.Semaphore(CONCURRENCY)

        async def fetch(entry: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
            async with semaphore:
                url = f"{base}/decks/{quote(entry['fileName'])}.json"
                try:
                    return entry, (await _get_json(client, url)).get("data", {})
                except httpx.HTTPError as error:
                    logger.warning("Could not load Jumpstart pack %s: %s", entry["fileName"], error)
                    return entry, None

        results = await asyncio.gather(*(fetch(e) for e in missing))

    added = 0
    async with sessionmaker() as session, session.begin():
        for code in sorted({e["code"] for e in missing}):
            first = min((e for e in missing if e["code"] == code), key=lambda e: e["fileName"])
            statement = insert(JumpstartProduct).values(
                code=code,
                name=set_names.get(code, code),
                release_date=_date(first.get("releaseDate")),
            )
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=["code"],
                    set_={"name": statement.excluded.name},
                )
            )
        for entry, deck in results:
            if deck is None:
                continue
            cards = pack_cards(deck)
            if not cards:
                continue
            values = {
                "file_name": entry["fileName"],
                "product_code": entry["code"],
                "name": entry.get("name") or entry["fileName"],
                "theme": theme_of(entry.get("name") or entry["fileName"]),
                "cards": cards,
                "colors": await _colors(session, [c["name"] for c in cards]),
            }
            statement = insert(JumpstartPack).values(**values)
            await session.execute(
                statement.on_conflict_do_update(index_elements=["file_name"], set_=values)
            )
            added += 1
        failed = sum(1 for _, deck in results if deck is None)
        if not failed:
            session.add(
                DataImport(
                    source=SOURCE,
                    version=version,
                    data_date=str(deck_list.get("meta", {}).get("date", "")),
                    card_count=len(entries),
                )
            )
    logger.info("Imported %d Jumpstart packs (%d listed)", added, len(entries))
    return added
