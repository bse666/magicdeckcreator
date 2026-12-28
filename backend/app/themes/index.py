"""In-memory card index for theme matching.

Theme matching runs regular expressions over oracle text, which is much faster
in memory than in SQL. The index is loaded on first use and reloaded when a
new card data import has finished.
"""

import asyncio
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cards.models import Card, DataImport
from app.themes.matching import IndexedCard

# Layouts that are not cards you can put in a constructed deck.
EXCLUDED_LAYOUTS = frozenset(
    {"token", "double_faced_token", "emblem", "art_series", "scheme", "planar", "vanguard"}
)


@dataclass(frozen=True, slots=True)
class CardIndex:
    key: tuple[int | None, int]
    cards: tuple[IndexedCard, ...]
    subtype_counts: Counter[str]
    keyword_counts: Counter[str]
    by_name: dict[str, IndexedCard]
    # Most common reminder text per keyword, e.g. "Flying" -> "This creature can't be ...".
    keyword_reminders: dict[str, str]


REMINDER = re.compile(r"\(([^()]{8,300})\)")


def _reminders(card: Card, counts: defaultdict[str, Counter[str]]) -> None:
    """Collect reminder texts printed right after a keyword on its own line."""
    for line in (card.oracle_text or "").splitlines():
        for keyword in card.keywords:
            if not line.startswith(keyword):
                continue
            found = REMINDER.search(line, len(keyword))
            if found and line[len(keyword) : found.start()].count(",") == 0:
                counts[keyword][found.group(1).strip()] += 1


def _indexed(card: Card) -> IndexedCard:
    return IndexedCard.build(
        name=card.name,
        oracle_text=card.oracle_text,
        face_names=[f.get("faceName", "") for f in card.faces],
        mana_cost=card.mana_cost,
        mana_value=card.mana_value,
        type_line=card.type_line,
        color_identity=list(card.color_identity),
        types=list(card.types),
        subtypes=list(card.subtypes),
        keywords=list(card.keywords),
        legalities=dict(card.legalities),
        edhrec_rank=card.edhrec_rank,
        scryfall_oracle_id=card.scryfall_oracle_id,
        power=card.power,
        toughness=card.toughness,
    )


async def _current_key(session: AsyncSession) -> tuple[int | None, int]:
    last_import = await session.scalar(select(func.max(DataImport.id)))
    count = await session.scalar(select(func.count()).select_from(Card)) or 0
    return last_import, count


async def _load(session: AsyncSession, key: tuple[int | None, int]) -> CardIndex:
    rows = await session.execute(
        select(Card).where(Card.is_funny.is_(False), Card.layout.not_in(EXCLUDED_LAYOUTS))
    )
    reminders: defaultdict[str, Counter[str]] = defaultdict(Counter)
    loaded = []
    for card in rows.scalars():
        loaded.append(_indexed(card))
        _reminders(card, reminders)
    cards = tuple(loaded)
    return CardIndex(
        key=key,
        cards=cards,
        subtype_counts=Counter(s for c in cards for s in c.subtypes),
        keyword_counts=Counter(k for c in cards for k in c.keywords),
        by_name={c.name: c for c in cards},
        keyword_reminders={k: texts.most_common(1)[0][0] for k, texts in reminders.items()},
    )


_index: CardIndex | None = None
_lock = asyncio.Lock()


async def get_card_index(session: AsyncSession) -> CardIndex:
    """Return the index, reloading it when the card data has changed."""
    global _index
    key = await _current_key(session)
    if _index is not None and _index.key == key:
        return _index
    async with _lock:
        if _index is None or _index.key != key:
            _index = await _load(session, key)
        return _index


def reset_card_index() -> None:
    """Forget the loaded index (used by tests that replace the card data)."""
    global _index
    _index = None
