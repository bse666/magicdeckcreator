"""HTTP API for card data."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cards.importer import latest_import
from app.cards.models import Card, ScryfallCard
from app.db import get_session

router = APIRouter(prefix="/api/cards", tags=["cards"])

Session = Annotated[AsyncSession, Depends(get_session)]


class CardSummary(BaseModel):
    name: str
    mana_cost: str | None
    mana_value: float
    type_line: str
    color_identity: list[str]
    scryfall_oracle_id: str | None


class ImportStatus(BaseModel):
    imported: bool
    version: str | None = None
    data_date: str | None = None
    card_count: int = 0
    imported_at: datetime | None = None


@router.get("/search")
async def search_cards(
    session: Session,
    q: Annotated[str, Query(min_length=2, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[CardSummary]:
    """Typo-tolerant card name search using pg_trgm (indexed similarity operators)."""
    term = q.strip()
    pattern = f"%{term.replace('%', r'\%').replace('_', r'\_')}%"
    rank = func.greatest(func.similarity(Card.name, term), func.word_similarity(term, Card.name))
    statement = (
        select(Card)
        .where(or_(Card.name.ilike(pattern), Card.name.op("%")(term), Card.name.op("%>")(term)))
        .order_by(
            case((func.lower(Card.name) == term.lower(), 0), else_=1),
            case((Card.name.ilike(f"{term}%"), 0), else_=1),
            rank.desc(),
            Card.name,
        )
        .limit(limit)
    )
    cards = (await session.execute(statement)).scalars().all()
    return [
        CardSummary(
            name=c.name,
            mana_cost=c.mana_cost,
            mana_value=c.mana_value,
            type_line=c.type_line,
            color_identity=c.color_identity,
            scryfall_oracle_id=c.scryfall_oracle_id,
        )
        for c in cards
    ]


@router.get("/status")
async def import_status(session: Session) -> ImportStatus:
    last = await latest_import(session)
    if last is None:
        return ImportStatus(imported=False)
    return ImportStatus(
        imported=True,
        version=last.version,
        data_date=last.data_date,
        card_count=last.card_count,
        imported_at=last.imported_at,
    )


class CardImages(BaseModel):
    """Image links and prices from Scryfall (prices are daily snapshots)."""

    small: str | None
    normal: str | None
    back: str | None
    scryfall_uri: str | None
    usd: str | None
    eur: str | None
    tix: str | None


@router.get("/images")
async def card_images(
    session: Session,
    names: Annotated[list[str], Query(max_length=250)],
) -> dict[str, CardImages]:
    """Scryfall images and prices for the given card names (unknown names are left out)."""
    wanted = {n for n in names if 0 < len(n) <= 200}
    if not wanted:
        return {}
    rows = await session.execute(
        select(Card.name, ScryfallCard)
        .join(ScryfallCard, ScryfallCard.oracle_id == Card.scryfall_oracle_id)
        .where(Card.name.in_(wanted))
    )
    return {
        name: CardImages(
            small=extra.image_small,
            normal=extra.image_normal,
            back=extra.back_image_normal,
            scryfall_uri=extra.scryfall_uri,
            usd=extra.price_usd,
            eur=extra.price_eur,
            tix=extra.price_tix,
        )
        for name, extra in rows
    }
