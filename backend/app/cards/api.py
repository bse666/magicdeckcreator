"""HTTP API for card data."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cards.image_cache import ImageCache, ImageFetchError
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
    # The card's printed name in the requested language, if known.
    local_name: str | None = None


# UI language codes and the language names MTGJSON uses for foreign card data.
LANGUAGES = {
    "de": "German",
    "fr": "French",
    "it": "Italian",
    "es": "Spanish",
    "pt": "Portuguese (Brazil)",
    "ja": "Japanese",
    "ko": "Korean",
    "ru": "Russian",
    "zh": "Chinese Simplified",
}

ImageKind = Literal["small", "normal", "back"]
CACHE_SECONDS = 7 * 86400


def _image_cache(request: Request) -> ImageCache | None:
    cache: ImageCache | None = getattr(request.app.state, "image_cache", None)
    return cache


def _source(extra: ScryfallCard, kind: ImageKind) -> str | None:
    return {
        "small": extra.image_small,
        "normal": extra.image_normal,
        "back": extra.back_image_normal,
    }[kind]


@router.get("/images")
async def card_images(
    request: Request,
    session: Session,
    names: Annotated[list[str], Query(max_length=250)],
    lang: Annotated[str | None, Query(max_length=10)] = None,
) -> dict[str, CardImages]:
    """Scryfall images and prices for the given card names, and their names in ``lang``
    (a UI language code such as ``de``). Unknown names are left out."""
    wanted = {n for n in names if 0 < len(n) <= 200}
    if not wanted:
        return {}
    language = LANGUAGES.get((lang or "").split("-")[0].lower())
    rows = await session.execute(
        select(Card.name, Card.foreign_names, ScryfallCard)
        .outerjoin(ScryfallCard, ScryfallCard.oracle_id == Card.scryfall_oracle_id)
        .where(Card.name.in_(wanted))
    )
    cached = _image_cache(request) is not None

    def link(extra: ScryfallCard | None, kind: ImageKind) -> str | None:
        if extra is None:
            return None
        source = _source(extra, kind)
        if source is None or not cached:
            return source
        return f"/api/cards/images/{extra.oracle_id}/{kind}"

    return {
        name: CardImages(
            small=link(extra, "small"),
            normal=link(extra, "normal"),
            back=link(extra, "back"),
            scryfall_uri=extra.scryfall_uri if extra else None,
            usd=extra.price_usd if extra else None,
            eur=extra.price_eur if extra else None,
            tix=extra.price_tix if extra else None,
            local_name=local,
        )
        for name, foreign, extra in rows
        if (local := (foreign or {}).get(language) if language else None) or extra is not None
    }


@router.get("/images/{oracle_id}/{kind}", response_class=FileResponse)
async def card_image(
    request: Request,
    session: Session,
    oracle_id: Annotated[str, Path(pattern=r"^[0-9a-f-]{36}$")],
    kind: ImageKind,
) -> FileResponse:
    """A card image from the local cache, fetched from Scryfall on first use."""
    cache = _image_cache(request)
    extra = await session.get(ScryfallCard, oracle_id)
    source = _source(extra, kind) if extra else None
    # Give the database connection back before a possibly slow download.
    await session.close()
    if cache is None or source is None:
        raise HTTPException(status_code=404, detail={"code": "image_not_found"})
    try:
        image = await cache.get(source)
    except ImageFetchError as error:
        raise HTTPException(status_code=502, detail={"code": "image_unavailable"}) from error
    return FileResponse(
        image.path,
        media_type=image.media_type,
        headers={"Cache-Control": f"public, max-age={CACHE_SECONDS}"},
    )
