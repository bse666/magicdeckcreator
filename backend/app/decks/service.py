"""Deck persistence and card name resolution."""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass

from sqlalchemy import bindparam, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cards.models import Card
from app.decks.decklist import Entry
from app.decks.models import Deck, DeckCard


def new_edit_token() -> tuple[str, str]:
    """Return a new secret edit token and the hash that is stored."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_matches(deck: Deck, token: str | None) -> bool:
    return token is not None and hmac.compare_digest(deck.edit_token_hash, hash_token(token))


FOREIGN_NAMES = text(
    "SELECT c.name, f.value FROM cards AS c, jsonb_each_text(c.foreign_names) AS f"
    " WHERE lower(f.value) IN :names"
)


@dataclass
class Resolved:
    entries: list[Entry]
    unknown: list[str]


async def resolve_entries(session: AsyncSession, entries: list[Entry]) -> Resolved:
    """Map typed names to card names (case-insensitive; front face of multi-face cards)."""
    wanted = {e.name.lower() for e in entries}
    if not wanted:
        return Resolved(entries=[], unknown=[])
    front = func.lower(func.split_part(Card.name, " // ", 1))
    rows = await session.execute(
        select(Card.name).where(or_(func.lower(Card.name).in_(wanted), front.in_(wanted)))
    )
    canonical: dict[str, str] = {}
    for (name,) in rows:
        canonical.setdefault(name.lower(), name)
        canonical.setdefault(name.split(" // ")[0].lower(), name)
    missing = wanted - canonical.keys()
    if missing:
        # Printed names in other languages, e.g. German decklists or collections.
        foreign = await session.execute(
            FOREIGN_NAMES.bindparams(bindparam("names", list(missing), expanding=True))
        )
        for name, local in foreign:
            canonical.setdefault(local.lower(), name)

    merged: dict[tuple[str, str], int] = {}
    unknown: list[str] = []
    for entry in entries:
        match = canonical.get(entry.name.lower())
        if match is None:
            if entry.name not in unknown:
                unknown.append(entry.name)
            continue
        key = (match, entry.board)
        merged[key] = merged.get(key, 0) + entry.quantity
    return Resolved(entries=[Entry(n, q, b) for (n, b), q in merged.items()], unknown=unknown)


async def load_cards(session: AsyncSession, names: set[str]) -> dict[str, Card]:
    if not names:
        return {}
    rows = await session.execute(select(Card).where(Card.name.in_(names)))
    return {card.name: card for card in rows.scalars()}


def set_cards(deck: Deck, entries: list[Entry]) -> None:
    deck.cards = [DeckCard(card_name=e.name, board=e.board, quantity=e.quantity) for e in entries]


def entries_of(deck: Deck) -> list[Entry]:
    return [Entry(c.card_name, c.quantity, c.board) for c in deck.cards]


async def get_deck(session: AsyncSession, deck_id: uuid.UUID) -> Deck | None:
    return await session.get(Deck, deck_id)
