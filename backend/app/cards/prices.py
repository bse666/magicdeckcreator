"""Card prices in EUR from the Scryfall snapshot, kept in memory per card data import."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cards.models import Card, ScryfallCard

_prices: dict[tuple[int | None, int], dict[str, float]] = {}


def _parse(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


async def eur_prices(session: AsyncSession, key: tuple[int | None, int]) -> dict[str, float]:
    """Cheapest known EUR price per card name; ``key`` is the card index key."""
    if key not in _prices:
        rows = await session.execute(
            select(Card.name, ScryfallCard.price_eur)
            .join(ScryfallCard, ScryfallCard.oracle_id == Card.scryfall_oracle_id)
            .where(ScryfallCard.price_eur.is_not(None))
        )
        loaded: dict[str, float] = {}
        for name, raw in rows:
            price = _parse(raw)
            if price is not None:
                loaded[name] = price
        _prices.clear()
        _prices[key] = loaded
    return _prices[key]


def reset_prices() -> None:
    _prices.clear()
