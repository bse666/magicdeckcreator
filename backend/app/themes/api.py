"""HTTP API for themes, tag suggestions and theme matching."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.collections.api import owned_cards
from app.db import get_session
from app.formats.rules import get_rules
from app.themes.catalog import Role, load_themes
from app.themes.index import get_card_index
from app.themes.matching import IndexedCard, Tag, TagKind, rank_cards
from app.themes.related import RELATED_POOL, related_tags, tag_info
from app.themes.suggest import suggest

router = APIRouter(prefix="/api/themes", tags=["themes"])

Session = Annotated[AsyncSession, Depends(get_session)]
Color = Literal["W", "U", "B", "R", "G"]
PLAYABLE = ("Legal", "Restricted")


class ThemeOut(BaseModel):
    id: str
    name: str
    aliases: list[str]


class SuggestionOut(BaseModel):
    kind: TagKind
    value: str
    label: str
    matched: str
    card_count: int | None


class TagIn(BaseModel):
    kind: TagKind
    value: str = Field(min_length=1, max_length=60)


class MatchRequest(BaseModel):
    tags: list[TagIn] = Field(min_length=1, max_length=5)
    format: str | None = None
    colors: list[Color] | None = None
    limit: int = Field(default=60, ge=1, le=200)
    # Only cards of this collection (the cards a player owns).
    collection: uuid.UUID | None = None


class TagMatchOut(BaseModel):
    kind: TagKind
    value: str
    roles: list[Role]
    score: int


class MatchedCard(BaseModel):
    name: str
    mana_cost: str | None
    mana_value: float
    type_line: str
    color_identity: list[str]
    scryfall_oracle_id: str | None
    score: float
    matches: list[TagMatchOut]


class MatchResult(BaseModel):
    total: int
    cards: list[MatchedCard]


@router.get("")
async def list_themes() -> list[ThemeOut]:
    return [ThemeOut(id=t.id, name=t.name, aliases=t.aliases) for t in load_themes().themes]


@router.get("/suggest")
async def suggest_tags(
    session: Session,
    q: Annotated[str, Query(min_length=1, max_length=60)],
    limit: Annotated[int, Query(ge=1, le=30)] = 10,
) -> list[SuggestionOut]:
    """Typo-tolerant suggestions across curated themes, card types and keywords."""
    index = await get_card_index(session)
    return [
        SuggestionOut(
            kind=s.kind, value=s.value, label=s.label, matched=s.matched, card_count=s.card_count
        )
        for s in suggest(q, load_themes().themes, index, limit)
    ]


def _playable(
    card: IndexedCard,
    format_id: str | None,
    colors: set[str] | None,
    owned: dict[str, int] | None = None,
) -> bool:
    if format_id is not None and card.legalities.get(format_id) not in PLAYABLE:
        return False
    if owned is not None and owned.get(card.name, 0) <= 0:
        return False
    return colors is None or set(card.color_identity) <= colors


class TagInfoOut(BaseModel):
    kind: TagKind
    value: str
    card_count: int
    # Share of the cards that are creatures (tells creature types from others).
    creature_share: float
    colors: list[Color]
    examples: list[str]
    # Keywords: the reminder text most cards print for it (English).
    reminder: str | None


class RelatedOut(SuggestionOut):
    shared: int


class RelatedRequest(MatchRequest):
    limit: int = Field(default=8, ge=1, le=20)


@router.get("/info")
async def tag_details(
    session: Session,
    kind: TagKind,
    value: Annotated[str, Query(min_length=1, max_length=60)],
) -> TagInfoOut:
    """What a theme, card type or keyword is: card count, colors, examples."""
    themes = {t.id: t for t in load_themes().themes}
    if kind == "theme" and value not in themes:
        raise HTTPException(status_code=404, detail={"code": "unknown_theme"})
    index = await get_card_index(session)
    info = tag_info(index, Tag(kind, value), themes)
    return TagInfoOut(
        kind=info.kind,
        value=info.value,
        card_count=info.card_count,
        creature_share=info.creature_share,
        colors=info.colors,
        examples=info.examples,
        reminder=info.reminder,
    )


@router.post("/related")
async def related(session: Session, request: RelatedRequest) -> list[RelatedOut]:
    """Follow-up tags that many of the best-fitting cards share."""
    themes = {t.id: t for t in load_themes().themes}
    if request.format is not None and get_rules(request.format) is None:
        raise HTTPException(status_code=422, detail={"code": "unknown_format"})
    known = [Tag(t.kind, t.value) for t in request.tags if t.kind != "theme" or t.value in themes]
    tags = list(dict.fromkeys(known))
    if not tags:
        return []
    colors: set[str] | None = set(request.colors) if request.colors is not None else None
    owned = await owned_cards(session, request.collection) if request.collection else None
    index = await get_card_index(session)
    candidates = (c for c in index.cards if _playable(c, request.format, colors, owned))
    pool = [s.card for s in rank_cards(candidates, tags, themes)[:RELATED_POOL]]
    return [
        RelatedOut(
            kind=r.kind,
            value=r.value,
            label=r.label,
            matched=r.label,
            card_count=r.card_count,
            shared=r.shared,
        )
        for r in related_tags(index, pool, tags, themes, request.limit)
    ]


@router.post("/match")
async def match_cards(session: Session, request: MatchRequest) -> MatchResult:
    """Score cards by how well they fit the given themes, types and keywords."""
    themes = {t.id: t for t in load_themes().themes}
    if request.format is not None and get_rules(request.format) is None:
        raise HTTPException(status_code=422, detail={"code": "unknown_format"})
    unknown = [t.value for t in request.tags if t.kind == "theme" and t.value not in themes]
    if unknown:
        raise HTTPException(status_code=422, detail={"code": "unknown_themes", "themes": unknown})
    tags = list(dict.fromkeys(Tag(t.kind, t.value) for t in request.tags))
    colors: set[str] | None = set(request.colors) if request.colors is not None else None
    owned = await owned_cards(session, request.collection) if request.collection else None
    index = await get_card_index(session)
    candidates = (c for c in index.cards if _playable(c, request.format, colors, owned))
    ranked = rank_cards(candidates, tags, themes)
    return MatchResult(
        total=len(ranked),
        cards=[
            MatchedCard(
                name=s.card.name,
                mana_cost=s.card.mana_cost,
                mana_value=s.card.mana_value,
                type_line=s.card.type_line,
                color_identity=s.card.color_identity,
                scryfall_oracle_id=s.card.scryfall_oracle_id,
                score=round(s.score, 2),
                matches=[
                    TagMatchOut(
                        kind=m.tag.kind, value=m.tag.value, roles=list(m.roles), score=m.score
                    )
                    for m in s.matches
                ],
            )
            for s in ranked[: request.limit]
        ],
    )
