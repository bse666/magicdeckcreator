"""HTTP API for building decks from themes."""

import uuid
from collections import Counter
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.builder.analysis import Overview, analyze
from app.builder.build import (
    ARCHETYPES,
    Archetype,
    BuiltDeck,
    Pick,
    UnknownCommanderError,
    alternatives,
    bucket,
    build_commander_decks,
    build_decks,
)
from app.builder.roles import Function
from app.collections.api import owned_cards
from app.db import get_session
from app.decks.decklist import Entry
from app.decks.service import load_cards
from app.decks.validation import Validation, validate
from app.formats.rules import FormatRules, get_rules
from app.themes.api import Color, TagIn, TagMatchOut
from app.themes.catalog import load_themes
from app.themes.index import get_card_index
from app.themes.matching import Tag

router = APIRouter(prefix="/api/builder", tags=["builder"])

Session = Annotated[AsyncSession, Depends(get_session)]


class BuildRequest(BaseModel):
    tags: list[TagIn] = Field(min_length=1, max_length=5)
    format: str
    colors: list[Color] | None = Field(default=None, min_length=1, max_length=3)
    archetypes: list[Archetype] = Field(default=list(ARCHETYPES), min_length=1, max_length=3)
    # Commander format only: the commander to build around (best fit if empty).
    commander: str | None = Field(default=None, min_length=1, max_length=200)
    # Build only from the cards of this collection (basic lands are always available).
    collection: uuid.UUID | None = None


class BuiltCard(BaseModel):
    name: str
    quantity: int
    board: Literal["main", "side", "commander"] = "main"
    mana_cost: str | None
    mana_value: float
    type_line: str
    scryfall_oracle_id: str | None
    functions: list[Function]
    theme: list[TagMatchOut]


class DeckStats(BaseModel):
    lands: int
    spells: int
    creatures: int
    average_mana_value: float
    curve: dict[int, int]
    functions: dict[str, int]
    theme_cards: int


class Variant(BaseModel):
    archetype: Archetype
    colors: list[str]
    # Spell slots left empty (too few fitting cards, e.g. in a collection); basic lands fill them.
    missing_cards: int = 0
    cards: list[BuiltCard]
    stats: DeckStats
    validation: Validation
    overview: Overview


class CommanderOption(BaseModel):
    name: str
    mana_cost: str | None
    type_line: str
    color_identity: list[str]
    scryfall_oracle_id: str | None


class BuildResult(BaseModel):
    format: str
    colors: list[str]
    variants: list[Variant]
    # Commander format: commanders that fit the tags, the chosen one first.
    commander_options: list[CommanderOption] = []


def _cards(deck: BuiltDeck, basics: dict[str, BuiltCard]) -> list[BuiltCard]:
    picks: list[tuple[Pick, Literal["main", "commander"]]] = [(p, "main") for p in deck.picks]
    if deck.commander:
        picks.insert(0, (deck.commander, "commander"))
    built = [
        BuiltCard(
            name=p.card.name,
            quantity=p.quantity,
            board=board,
            mana_cost=p.card.mana_cost,
            mana_value=p.card.mana_value,
            type_line=p.card.type_line,
            scryfall_oracle_id=p.card.scryfall_oracle_id,
            functions=sorted(p.functions),
            theme=[
                TagMatchOut(kind=m.tag.kind, value=m.tag.value, roles=list(m.roles), score=m.score)
                for m in (p.theme.matches if p.theme else ())
            ],
        )
        for p, board in picks
    ]
    for name, quantity in deck.basics.items():
        template = basics.get(name)
        built.append(
            BuiltCard(
                name=name,
                quantity=quantity,
                mana_cost=None,
                mana_value=0,
                type_line=template.type_line if template else f"Basic Land — {name}",
                scryfall_oracle_id=template.scryfall_oracle_id if template else None,
                functions=[],
                theme=[],
            )
        )
    return built


def _stats(deck: BuiltDeck) -> DeckStats:
    spells = [p for p in deck.picks if "Land" not in p.card.types]
    lands = sum(p.quantity for p in deck.picks if "Land" in p.card.types) + sum(
        deck.basics.values()
    )
    curve: Counter[int] = Counter()
    roles: Counter[str] = Counter()
    for pick in spells:
        curve[bucket(pick.card)] += pick.quantity
        for role in pick.functions:
            roles[role] += pick.quantity
    count = sum(p.quantity for p in spells)
    total_mv = sum(p.card.mana_value * p.quantity for p in spells)
    return DeckStats(
        lands=lands,
        spells=count,
        creatures=roles["creature"],
        average_mana_value=round(total_mv / count, 2) if count else 0.0,
        curve={n: curve[n] for n in range(1, 7)},
        functions=dict(sorted(roles.items())),
        theme_cards=sum(p.quantity for p in spells if p.theme is not None),
    )


async def _validate(session: AsyncSession, deck: BuiltDeck, rules: FormatRules) -> Validation:
    entries = [Entry(p.card.name, p.quantity, "main") for p in deck.picks]
    if deck.commander:
        entries.append(Entry(deck.commander.card.name, 1, "commander"))
    entries += [Entry(name, n, "main") for name, n in deck.basics.items()]
    cards = await load_cards(session, {e.name for e in entries})
    return validate(entries, cards, rules)


@router.post("/decks")
async def build(session: Session, request: BuildRequest) -> BuildResult:
    """Build one deck per archetype for the given tags, format and colors."""
    rules = get_rules(request.format)
    if rules is None or rules.limited:
        raise HTTPException(status_code=422, detail={"code": "unknown_format"})
    themes = {t.id: t for t in load_themes().themes}
    unknown = [t.value for t in request.tags if t.kind == "theme" and t.value not in themes]
    if unknown:
        raise HTTPException(status_code=422, detail={"code": "unknown_themes", "themes": unknown})
    tags = list(dict.fromkeys(Tag(t.kind, t.value) for t in request.tags))
    owned = await owned_cards(session, request.collection) if request.collection else None
    index = await get_card_index(session)
    archetypes = list(dict.fromkeys(request.archetypes))
    options: list[CommanderOption] = []
    if rules.commander:
        try:
            colors, decks, leaders = build_commander_decks(
                tags,
                themes,
                index.cards,
                rules.id,
                rules,
                colors=request.colors,
                archetypes=archetypes,
                commander_name=request.commander,
                owned=owned,
            )
        except UnknownCommanderError as error:
            raise HTTPException(
                status_code=422, detail={"code": "unknown_commander", "commander": str(error)}
            ) from error
        options = [
            CommanderOption(
                name=c.name,
                mana_cost=c.mana_cost,
                type_line=c.type_line,
                color_identity=c.color_identity,
                scryfall_oracle_id=c.scryfall_oracle_id,
            )
            for c in leaders
        ]
    else:
        colors, decks = build_decks(
            tags,
            themes,
            index.cards,
            rules.id,
            rules,
            colors=request.colors,
            archetypes=archetypes,
            owned=owned,
        )
    if not any(d.picks for d in decks):
        raise HTTPException(status_code=422, detail={"code": "no_cards"})
    basics = {c.name: c for c in index.cards if c.type_line.startswith("Basic Land")}
    basic_cards = {
        name: BuiltCard(
            name=name,
            quantity=0,
            mana_cost=None,
            mana_value=0,
            type_line=card.type_line,
            scryfall_oracle_id=card.scryfall_oracle_id,
            functions=[],
            theme=[],
        )
        for name, card in basics.items()
    }
    return BuildResult(
        format=rules.id,
        colors=colors,
        variants=[
            Variant(
                archetype=deck.archetype,
                colors=deck.colors,
                missing_cards=deck.missing,
                cards=_cards(deck, basic_cards),
                stats=_stats(deck),
                validation=await _validate(session, deck, rules),
                overview=analyze(
                    [(p.card, p.quantity) for p in deck.picks]
                    + ([(deck.commander.card, 1)] if deck.commander else [])
                    + [
                        (index.by_name[name], n)
                        for name, n in deck.basics.items()
                        if name in index.by_name
                    ],
                    tags,
                    themes,
                    deck.archetype,
                ),
            )
            for deck in decks
        ],
        commander_options=options,
    )


class AlternativesRequest(BaseModel):
    format: str
    card: str = Field(min_length=1, max_length=200)
    # Names of the cards in the deck; they are not suggested again.
    deck: list[str] = Field(default=[], max_length=250)
    tags: list[TagIn] = Field(default=[], max_length=5)
    # Colors (or commander color identity) the replacement must fit in.
    colors: list[Color] = Field(default=[], max_length=5)
    limit: int = Field(default=8, ge=1, le=20)
    collection: uuid.UUID | None = None


class AlternativeOut(BaseModel):
    name: str
    mana_cost: str | None
    mana_value: float
    type_line: str
    scryfall_oracle_id: str | None
    functions: list[Function]
    theme: list[TagMatchOut]
    score: float


class AlternativesResult(BaseModel):
    card: str
    alternatives: list[AlternativeOut]


@router.post("/alternatives")
async def card_alternatives(session: Session, request: AlternativesRequest) -> AlternativesResult:
    """Cards that could replace one card of a deck, best first."""
    rules = get_rules(request.format)
    if rules is None or rules.limited:
        raise HTTPException(status_code=422, detail={"code": "unknown_format"})
    owned = await owned_cards(session, request.collection) if request.collection else None
    index = await get_card_index(session)
    target = index.by_name.get(request.card)
    if target is None:
        raise HTTPException(status_code=404, detail={"code": "unknown_card"})
    themes = {t.id: t for t in load_themes().themes}
    tags = [Tag(t.kind, t.value) for t in request.tags if t.kind != "theme" or t.value in themes]
    colors: list[str] = list(request.colors)
    if not colors:
        for name in request.deck:
            card = index.by_name.get(name)
            colors.extend(card.color_identity if card else [])
        colors.extend(target.color_identity)
    found = alternatives(
        target,
        request.deck,
        tags,
        themes,
        index.cards,
        rules.id,
        sorted(set(colors)),
        request.limit,
        owned,
    )
    return AlternativesResult(
        card=target.name,
        alternatives=[
            AlternativeOut(
                name=a.card.name,
                mana_cost=a.card.mana_cost,
                mana_value=a.card.mana_value,
                type_line=a.card.type_line,
                scryfall_oracle_id=a.card.scryfall_oracle_id,
                functions=sorted(a.functions),
                theme=[
                    TagMatchOut(
                        kind=m.tag.kind, value=m.tag.value, roles=list(m.roles), score=m.score
                    )
                    for m in (a.theme.matches if a.theme else ())
                ],
                score=a.score,
            )
            for a in found
        ],
    )
