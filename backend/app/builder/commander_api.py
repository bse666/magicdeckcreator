"""HTTP API for commander-first deck building: find a commander, get card tips for it."""

import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import String, and_, case, column, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.builder.api import CommanderOption, EditCard
from app.builder.build import COLORS, Archetype, buildable, can_lead
from app.builder.commander import (
    FORMAT_ID,
    CommanderTag,
    CommanderTips,
    GroupId,
    Tip,
    TipCode,
    chosen_tags,
    commander_tags,
    commander_tips,
)
from app.builder.mana import land_colors
from app.builder.roles import Function
from app.cards.models import Card
from app.cards.prices import eur_prices
from app.collections.api import owned_cards
from app.db import get_session
from app.formats.commander import CAN_BE_COMMANDER, CREATURE_OFF_BATTLEFIELD
from app.themes.api import TagIn
from app.themes.catalog import Role, load_themes
from app.themes.index import CardIndex, get_card_index
from app.themes.matching import IndexedCard, Tag, TagKind

router = APIRouter(prefix="/api/commanders", tags=["commanders"])

Session = Annotated[AsyncSession, Depends(get_session)]
# Name matches looked at before the filters (colors, collection) apply.
SEARCH_POOL = 300
MIN_SIMILARITY = 0.5


class CommanderFound(CommanderOption):
    # Copies in the collection (None without a collection).
    owned: int | None = None


async def _names_like(session: AsyncSession, query: str) -> list[str]:
    """Names of possible commanders that match a typed name (typos and printed names in
    other languages included), best first."""
    pattern = "%" + query.replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_") + "%"
    similarity = func.word_similarity(query, Card.name)
    printed = func.jsonb_each_text(Card.foreign_names).table_valued(
        column("key", String), column("value", String)
    )
    foreign = exists(select(1).select_from(printed).where(printed.c.value.ilike(pattern)))
    rows = await session.execute(
        select(Card.name)
        .where(
            and_(
                or_(
                    # Only a first cut; can_lead checks the exact rule.
                    Card.type_line.regexp_match("Legendary.*(Creature|Vehicle|Spacecraft)"),
                    Card.oracle_text.contains(CAN_BE_COMMANDER),
                    Card.oracle_text.contains(CREATURE_OFF_BATTLEFIELD),
                ),
                or_(Card.name.ilike(pattern), similarity >= MIN_SIMILARITY, foreign),
            )
        )
        .order_by(
            case((func.lower(Card.name) == query.lower(), 0), else_=1),
            case((Card.name.ilike(pattern[1:]), 0), (Card.name.ilike(pattern), 1), else_=2),
            case((foreign, 0), else_=1),
            similarity.desc(),
            func.coalesce(Card.edhrec_rank, 10**9),
            Card.name,
        )
        .limit(SEARCH_POOL)
    )
    return list(rows.scalars())


@router.get("")
async def find_commanders(
    session: Session,
    q: Annotated[str, Query(max_length=100)] = "",
    colors: Annotated[str, Query(pattern="^[WUBRG]{0,5}$")] = "",
    collection: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 12,
) -> list[CommanderFound]:
    """Cards that can lead a Commander deck, by name (any language, typos allowed) or, without
    a name, the most played ones. ``colors`` keeps commanders with exactly that color
    identity, ``collection`` only owned ones."""
    index = await get_card_index(session)
    owned = await owned_cards(session, collection) if collection else None
    query = q.strip()
    if query:
        found = [index.by_name[n] for n in await _names_like(session, query) if n in index.by_name]
    else:
        found = sorted(
            index.cards,
            key=lambda c: (c.edhrec_rank if c.edhrec_rank is not None else 10**9, c.name),
        )
    result: list[CommanderFound] = []
    for card in found:
        if not can_lead(card, FORMAT_ID) or not buildable(card):
            continue
        if colors and set(card.color_identity) != set(colors):
            continue
        if owned is not None and owned.get(card.name, 0) <= 0:
            continue
        result.append(
            CommanderFound(
                **commander_option(card).model_dump(),
                owned=None if owned is None else owned.get(card.name, 0),
            )
        )
        if len(result) >= limit:
            break
    return result


class TipsRequest(BaseModel):
    commanders: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        min_length=1, max_length=2
    )
    # The deck so far, including changes that are not saved yet.
    cards: list[EditCard] = Field(default=[], max_length=250)
    # Themes to give tips for; leave out to use what the commanders' texts suggest.
    tags: list[TagIn] | None = Field(default=None, max_length=5)
    archetype: Archetype | None = None
    # Cards per group.
    limit: int = Field(default=8, ge=1, le=20)
    collection: uuid.UUID | None = None
    # With a collection: also suggest cards it lacks (owned ones rank higher).
    suggest_unowned: bool = False


class CommanderTagOut(BaseModel):
    kind: TagKind
    value: str
    # What the commander does for the tag: "payoff" rewards it, "enabler" makes it happen.
    roles: list[Role]


class TipReasonOut(BaseModel):
    code: TipCode
    # The tag or role the reason refers to.
    kind: TagKind | None = None
    value: str | None = None
    role: Function | None = None


class TipOut(BaseModel):
    name: str
    mana_cost: str | None
    mana_value: float
    type_line: str
    scryfall_oracle_id: str | None
    functions: list[Function]
    reasons: list[TipReasonOut]
    price_eur: float | None = None
    produces: list[str] = []
    # Copies in the collection (None without a collection).
    owned: int | None = None


class TipGroupOut(BaseModel):
    id: GroupId
    tag: TagIn | None = None
    have: int | None = None
    need: int | None = None
    cards: list[TipOut]


class TipsResult(BaseModel):
    commanders: list[CommanderOption]
    colors: list[str]
    # Every theme the commanders' texts suggest, whether or not tips were asked for it.
    tags: list[CommanderTagOut]
    groups: list[TipGroupOut]


@dataclass(slots=True)
class TipsData:
    """Everything the tips are made from; the Claude assistant uses it as context."""

    index: CardIndex
    commanders: list[IndexedCard]
    main: list[tuple[IndexedCard, int]]
    derived: list[CommanderTag]
    tips: CommanderTips
    prices: Mapping[str, float]
    collection: dict[str, int] | None
    # Only cards of the collection may be suggested.
    owned_only: bool


def commander_option(card: IndexedCard) -> CommanderOption:
    return CommanderOption(
        name=card.name,
        mana_cost=card.mana_cost,
        type_line=card.type_line,
        color_identity=sorted(card.color_identity, key=COLORS.index),
        scryfall_oracle_id=card.scryfall_oracle_id,
    )


def _derived(commanders: Sequence[IndexedCard], index: CardIndex) -> list[CommanderTag]:
    themes = {t.id: t for t in load_themes().themes}
    found: dict[Tag, CommanderTag] = {}
    for commander in commanders:
        for tag in commander_tags(commander, themes, index.subtype_counts, index.keyword_counts):
            known = found.get(tag.tag)
            if known is None or known.strength < tag.strength:
                found[tag.tag] = tag
    return sorted(found.values(), key=lambda t: -t.strength)[:5]


async def gather_tips(session: AsyncSession, request: TipsRequest) -> TipsData:
    index = await get_card_index(session)
    unknown = [name for name in request.commanders if name not in index.by_name]
    if unknown:
        raise HTTPException(
            status_code=422, detail={"code": "unknown_commander", "commander": unknown[0]}
        )
    commanders = [index.by_name[name] for name in dict.fromkeys(request.commanders)]
    collection = await owned_cards(session, request.collection) if request.collection else None
    themes = {t.id: t for t in load_themes().themes}
    derived = _derived(commanders, index)
    wanted = (
        None
        if request.tags is None
        else [Tag(t.kind, t.value) for t in request.tags if t.kind != "theme" or t.value in themes]
    )
    counts: Counter[str] = Counter()
    for entry in request.cards:
        if entry.board == "main" and entry.name in index.by_name:
            counts[entry.name] += entry.quantity
    main = [(index.by_name[name], n) for name, n in counts.items()]
    tips = commander_tips(
        commanders,
        main,
        chosen_tags(derived, wanted),
        themes,
        index.cards,
        request.archetype,
        owned=None if request.suggest_unowned else collection,
        preferred=collection if request.suggest_unowned else None,
        limit=request.limit,
    )
    return TipsData(
        index=index,
        commanders=commanders,
        main=main,
        derived=derived,
        tips=tips,
        prices=await eur_prices(session, index.key),
        collection=collection,
        owned_only=collection is not None and not request.suggest_unowned,
    )


def tip_out(tip: Tip, data: TipsData) -> TipOut:
    card = tip.card
    return TipOut(
        name=card.name,
        mana_cost=card.mana_cost,
        mana_value=card.mana_value,
        type_line=card.type_line,
        scryfall_oracle_id=card.scryfall_oracle_id,
        functions=sorted(tip.functions),
        reasons=[
            TipReasonOut(
                code=r.code,
                kind=r.tag.kind if r.tag else None,
                value=r.tag.value if r.tag else None,
                role=r.role,
            )
            for r in tip.reasons
        ],
        price_eur=data.prices.get(card.name),
        produces=land_colors(card),
        owned=None if data.collection is None else data.collection.get(card.name, 0),
    )


@router.post("/tips")
async def tips(session: Session, request: TipsRequest) -> TipsResult:
    """Cards that fit the commander, grouped by why: one group per theme, then ramp, card
    draw, removal, board wipes, protection and lands with how many the deck has and needs."""
    data = await gather_tips(session, request)
    return TipsResult(
        commanders=[commander_option(c) for c in data.commanders],
        colors=data.tips.colors,
        tags=[
            CommanderTagOut(kind=t.tag.kind, value=t.tag.value, roles=list(t.roles))
            for t in data.derived
        ],
        groups=[
            TipGroupOut(
                id=g.id,
                tag=TagIn(kind=g.tag.kind, value=g.tag.value) if g.tag else None,
                have=g.have,
                need=g.need,
                cards=[tip_out(t, data) for t in g.tips],
            )
            for g in data.tips.groups
        ],
    )
