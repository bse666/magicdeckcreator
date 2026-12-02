"""Draftable sets from MTGJSON: the set list, and booster data loaded on first use."""

import logging
from datetime import date
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.draft.models import DraftSet

logger = logging.getLogger(__name__)

DRAFT_SET_TYPES = frozenset({"core", "expansion", "masters", "draft_innovation"})
BOOSTER_PREFERENCE = ("draft", "play", "default")


def _client(settings: Settings, transport: httpx.AsyncBaseTransport | None) -> httpx.AsyncClient:
    headers = {"User-Agent": f"MagicDeckCreator/{settings.app_version} (+{settings.project_url})"}
    return httpx.AsyncClient(
        headers=headers,
        timeout=httpx.Timeout(30.0, read=120.0),
        follow_redirects=True,
        transport=transport,
    )


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def draftable(entry: dict[str, Any], today: date) -> bool:
    released = _date(entry.get("releaseDate"))
    return (
        entry.get("type") in DRAFT_SET_TYPES
        and not entry.get("isOnlineOnly")
        and not entry.get("isPartialPreview")
        and released is not None
        and released <= today
        and bool(entry.get("code"))
    )


async def import_set_list(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    today: date | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Store the draftable sets of MTGJSON's SetList; returns how many."""
    async with _client(settings, transport) as client:
        response = await client.get(f"{settings.mtgjson_base_url}/SetList.json")
        response.raise_for_status()
        entries = response.json().get("data", [])
    now = today or date.today()
    rows = [
        {
            "code": e["code"],
            "name": e.get("name") or e["code"],
            "set_type": e["type"],
            "release_date": _date(e.get("releaseDate")),
        }
        for e in entries
        if draftable(e, now)
    ]
    async with sessionmaker() as session, session.begin():
        for row in rows:
            statement = insert(DraftSet).values(**row)
            await session.execute(
                statement.on_conflict_do_update(
                    index_elements=["code"],
                    set_={k: statement.excluded[k] for k in ("name", "set_type", "release_date")},
                )
            )
    logger.info("Stored %d draftable sets", len(rows))
    return len(rows)


def set_data(data: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """The preferred booster definition and {uuid: {name, rarity}} of a set file."""
    boosters: dict[str, Any] = data.get("booster") or {}
    booster = next((boosters[k] for k in BOOSTER_PREFERENCE if k in boosters), None)
    cards = {
        card["uuid"]: {"name": card["name"], "rarity": card.get("rarity", "common")}
        for card in data.get("cards", [])
        if card.get("uuid") and card.get("name")
    }
    return booster, cards


async def ensure_set_data(
    session: AsyncSession,
    settings: Settings,
    code: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> DraftSet | None:
    """The set with its booster data, downloading the set file the first time."""
    draft_set = await session.get(DraftSet, code)
    if draft_set is None or draft_set.cards:
        return draft_set
    async with _client(settings, transport) as client:
        response = await client.get(f"{settings.mtgjson_base_url}/{code}.json")
        response.raise_for_status()
        booster, cards = set_data(response.json().get("data", {}))
    draft_set.booster = booster
    draft_set.cards = cards
    await session.commit()
    return draft_set


async def list_sets(session: AsyncSession) -> list[DraftSet]:
    rows = await session.scalars(
        select(DraftSet).order_by(DraftSet.release_date.desc().nulls_last(), DraftSet.code)
    )
    return list(rows)
