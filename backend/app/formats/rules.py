"""Load format rules and combine them with the banned/restricted lists in the database."""

import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cards.models import Card

RULES_FILE = Path(__file__).with_name("formats.json")


class FormatRules(BaseModel):
    id: str
    min_main_deck: int
    max_sideboard: int
    max_copies: int
    rarity: str | None
    rotating: bool
    official_url: str
    # Limited decks (drafts) may use any card; only the deck size is checked.
    limited: bool = False
    # Commander decks: exactly min_main_deck cards including one or two
    # commanders, singleton, all cards within the commanders' color identity.
    commander: bool = False


class FormatCatalog(BaseModel):
    rules_updated: str
    banned_list_url: str
    tournament_rules_url: str
    formats: list[FormatRules]


class FormatDetails(FormatRules):
    banned: list[str]
    restricted: list[str]
    legal_card_count: int


@lru_cache
def load_catalog() -> FormatCatalog:
    data = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    return FormatCatalog.model_validate(data)


LIMITED = FormatRules(
    id="limited",
    min_main_deck=40,
    max_sideboard=100,
    max_copies=0,
    rarity=None,
    rotating=False,
    official_url="https://magic.wizards.com/en/formats/booster-draft",
    limited=True,
)


def get_rules(format_id: str) -> FormatRules | None:
    """Rules of a constructed format, or of limited (decks from drafts)."""
    if format_id == LIMITED.id:
        return LIMITED
    return next((f for f in load_catalog().formats if f.id == format_id), None)


async def _names_with_status(session: AsyncSession, format_id: str, status: str) -> list[str]:
    statement = (
        select(Card.name).where(Card.legalities[format_id].astext == status).order_by(Card.name)
    )
    return list((await session.execute(statement)).scalars())


async def format_details(session: AsyncSession, rules: FormatRules) -> FormatDetails:
    status = Card.legalities[rules.id].astext
    banned = await _names_with_status(session, rules.id, "Banned")
    restricted = await _names_with_status(session, rules.id, "Restricted")
    legal_count = await session.scalar(select(func.count()).where(status == "Legal"))
    return FormatDetails(
        **rules.model_dump(),
        banned=banned,
        restricted=restricted,
        legal_card_count=int(legal_count or 0),
    )
