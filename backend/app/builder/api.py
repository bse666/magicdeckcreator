"""HTTP API for building decks from themes."""

import math
import uuid
from collections import Counter
from collections.abc import Mapping
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.builder.analysis import Overview, analyze
from app.builder.build import (
    ARCHETYPES,
    Archetype,
    Budget,
    BuiltDeck,
    Pick,
    UnknownCommanderError,
    alternatives,
    bucket,
    build_commander_decks,
    build_decks,
)
from app.builder.commander import commander_notes, commander_tags
from app.builder.edit import NeedCode, ReasonCode, suggest_edits
from app.builder.mana import land_colors
from app.builder.roles import Function
from app.cards.prices import eur_prices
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
    # May be empty when a commander is given: then its rules text decides the tags.
    tags: list[TagIn] = Field(default=[], max_length=5)
    format: str
    colors: list[Color] | None = Field(default=None, min_length=1, max_length=3)
    archetypes: list[Archetype] = Field(default=list(ARCHETYPES), min_length=1, max_length=3)
    # Commander format only: the commander to build around (best fit if empty).
    commander: str | None = Field(default=None, min_length=1, max_length=200)
    # Commander format only: cards every variant must have (unusable ones are ignored).
    include: list[Annotated[str, Field(max_length=200)]] = Field(default=[], max_length=60)
    # Build only from the cards of this collection (basic lands are always available).
    collection: uuid.UUID | None = None
    # With a collection: also use cards it lacks where they improve the deck
    # (owned cards are still preferred); such cards are marked as missing.
    suggest_unowned: bool = False
    # Price limit in EUR for each deck (Scryfall prices; basic lands count as free).
    budget_eur: float | None = Field(default=None, gt=0, le=100_000)

    @model_validator(mode="after")
    def tags_or_commander(self) -> BuildRequest:
        if not self.tags and self.commander is None:
            raise ValueError("Send at least one tag or a commander")
        return self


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
    # Lands: the colors of mana they make.
    produces: list[str] = []
    # Building from a collection with suggestions: copies that are not in the collection.
    missing: int = 0


class DeckStats(BaseModel):
    lands: int
    spells: int
    creatures: int
    average_mana_value: float
    curve: dict[int, int]
    functions: dict[str, int]
    theme_cards: int
    # Total EUR price of the cards with a known price (basic lands count as free).
    price_eur: float | None = None


class Variant(BaseModel):
    archetype: Archetype
    colors: list[str]
    # Spell slots left empty (too few fitting cards, e.g. in a collection); basic lands fill them.
    missing_cards: int = 0
    # The deck still costs more than the requested budget.
    over_budget: bool = False
    # Copies not in the collection (only when suggesting unowned cards) and their EUR price.
    unowned_cards: int = 0
    unowned_price_eur: float | None = None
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
    # The tags the decks were built for (taken from the commander if none were sent).
    tags: list[TagIn] = []
    variants: list[Variant]
    # Commander format: commanders that fit the tags, the chosen one first.
    commander_options: list[CommanderOption] = []


def _missing(name: str, quantity: int, owned: dict[str, int] | None) -> int:
    return 0 if owned is None else max(quantity - owned.get(name, 0), 0)


def _cards(
    deck: BuiltDeck, basics: dict[str, BuiltCard], owned: dict[str, int] | None = None
) -> list[BuiltCard]:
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
            produces=land_colors(p.card),
            missing=_missing(p.card.name, p.quantity, owned),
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
                produces=[COLOR_OF_BASIC[name]] if name in COLOR_OF_BASIC else [],
            )
        )
    return built


COLOR_OF_BASIC = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}


def _unowned_price(cards: list[BuiltCard], prices: Mapping[str, float]) -> float:
    """EUR price of the copies a player still needs (cards with a known price)."""
    return round(sum(prices.get(c.name, 0.0) * c.missing for c in cards), 2)


def _stats(deck: BuiltDeck, budget: Budget | None) -> DeckStats:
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
        price_eur=budget.total(deck) if budget else None,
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
    # Suggesting unowned cards: the collection only marks and favors cards, not limits them.
    preferred = owned if request.suggest_unowned else None
    if preferred is not None:
        owned = None
    index = await get_card_index(session)
    if not tags:
        if not rules.commander:
            raise HTTPException(status_code=422, detail={"code": "tags_required"})
        leader = index.by_name.get(request.commander or "")
        if leader is not None:
            derived = commander_tags(leader, themes, index.subtype_counts, index.keyword_counts)
            tags = [t.tag for t in derived]
    prices = await eur_prices(session, index.key)
    # With a collection, the cards you own are free: the budget counts what you still need.
    budget = Budget(request.budget_eur or math.inf, prices, owned or preferred or {})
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
                budget=budget if request.budget_eur else None,
                preferred=preferred,
                include=frozenset(request.include),
            )
        except UnknownCommanderError as error:
            if owned is not None and str(error) and owned.get(str(error), 0) <= 0:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "commander_not_owned", "commander": str(error)},
                ) from error
            if owned is not None and not str(error):
                # The collection holds no card that can lead a deck in this format.
                raise HTTPException(
                    status_code=422, detail={"code": "no_commander_in_collection"}
                ) from error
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
            budget=budget if request.budget_eur else None,
            preferred=preferred,
        )
    if not any(d.picks for d in decks):
        code = "no_cards_in_collection" if owned is not None else "no_cards"
        raise HTTPException(status_code=422, detail={"code": code})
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
    built = [(deck, _cards(deck, basic_cards, preferred)) for deck in decks]
    return BuildResult(
        format=rules.id,
        colors=colors,
        tags=[TagIn(kind=t.kind, value=t.value) for t in tags],
        variants=[
            Variant(
                archetype=deck.archetype,
                colors=deck.colors,
                missing_cards=deck.missing,
                over_budget=budget.total(deck) > budget.limit,
                unowned_cards=sum(c.missing for c in cards),
                unowned_price_eur=_unowned_price(cards, prices) if preferred is not None else None,
                cards=cards,
                stats=_stats(deck, budget),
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
                    commander_notes(
                        [deck.commander.card] if deck.commander else [],
                        [(p.card, p.quantity) for p in deck.picks],
                        themes,
                        index.subtype_counts,
                        index.keyword_counts,
                    ),
                ),
            )
            for deck, cards in built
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
    # With a collection: also suggest cards it lacks (owned ones rank higher).
    suggest_unowned: bool = False
    # Budget mode: only suggest cards with a known EUR price below the card's own price.
    cheaper: bool = False


class AlternativeOut(BaseModel):
    name: str
    mana_cost: str | None
    mana_value: float
    type_line: str
    scryfall_oracle_id: str | None
    functions: list[Function]
    theme: list[TagMatchOut]
    score: float
    price_eur: float | None = None
    produces: list[str] = []
    # Copies in the collection (None when no collection was given).
    owned: int | None = None


class AlternativesResult(BaseModel):
    card: str
    alternatives: list[AlternativeOut]


@router.post("/alternatives")
async def card_alternatives(session: Session, request: AlternativesRequest) -> AlternativesResult:
    """Cards that could replace one card of a deck, best first."""
    rules = get_rules(request.format)
    if rules is None or rules.limited:
        raise HTTPException(status_code=422, detail={"code": "unknown_format"})
    collection = await owned_cards(session, request.collection) if request.collection else None
    owned = None if request.suggest_unowned else collection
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
    prices = await eur_prices(session, index.key)
    own_price = prices.get(target.name)
    # Strictly cheaper: the highest price below the card's own (prices have cents).
    cap = (prices, own_price - 0.01) if request.cheaper and own_price is not None else None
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
        cap,
        collection if request.suggest_unowned else None,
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
                price_eur=prices.get(a.card.name),
                produces=land_colors(a.card),
                owned=None if collection is None else collection.get(a.card.name, 0),
            )
            for a in found
        ],
    )


class EditCard(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(ge=1, le=250)
    board: Literal["main", "side", "commander"] = "main"


class EditRequest(BaseModel):
    format: str
    # The deck as it is now, including changes that are not saved yet.
    cards: list[EditCard] = Field(default=[], max_length=250)
    tags: list[TagIn] = Field(default=[], max_length=5)
    archetype: Archetype | None = None
    # Cards just added or swapped in; suggestions include cards that work with them.
    changed: list[str] = Field(default=[], max_length=10)
    limit: int = Field(default=10, ge=1, le=30)
    collection: uuid.UUID | None = None
    # With a collection: also suggest cards it lacks (owned ones rank higher).
    suggest_unowned: bool = False


class NeedOut(BaseModel):
    code: NeedCode
    have: int
    need: int
    role: Function | None = None


class ReasonOut(BaseModel):
    code: ReasonCode
    value: str | None = None


class AddOut(BaseModel):
    name: str
    mana_cost: str | None
    mana_value: float
    type_line: str
    scryfall_oracle_id: str | None
    functions: list[Function]
    score: float
    reasons: list[ReasonOut]
    price_eur: float | None = None
    produces: list[str] = []
    # Copies in the collection (None without a collection).
    owned: int | None = None


class CutOut(BaseModel):
    name: str
    quantity: int
    reasons: list[ReasonOut]


class EditResult(BaseModel):
    archetype: Archetype
    colors: list[str]
    target_size: int
    main_count: int
    lands: int
    target_lands: int
    needs: list[NeedOut]
    add: list[AddOut]
    cut: list[CutOut]


@router.post("/edit-suggestions")
async def edit_suggestions(session: Session, request: EditRequest) -> EditResult:
    """What a deck being edited needs now: gaps, cards to add and cards to cut."""
    rules = get_rules(request.format)
    if rules is None or rules.limited:
        raise HTTPException(status_code=422, detail={"code": "unknown_format"})
    collection = await owned_cards(session, request.collection) if request.collection else None
    index = await get_card_index(session)
    themes = {t.id: t for t in load_themes().themes}
    tags = [Tag(t.kind, t.value) for t in request.tags if t.kind != "theme" or t.value in themes]
    counts: Counter[str] = Counter()
    commanders = []
    for entry in request.cards:
        card = index.by_name.get(entry.name)
        if card is None:
            continue
        if entry.board == "commander":
            commanders.append(card)
        elif entry.board == "main":
            counts[card.name] += entry.quantity
    main = [(index.by_name[name], n) for name, n in counts.items()]
    changed = [index.by_name[name] for name in request.changed if name in index.by_name]
    result = suggest_edits(
        main,
        commanders,
        tags,
        themes,
        index.cards,
        rules,
        request.archetype,
        changed,
        owned=None if request.suggest_unowned else collection,
        preferred=collection if request.suggest_unowned else None,
        limit=request.limit,
        subtypes=index.subtype_counts,
    )
    prices = await eur_prices(session, index.key)
    return EditResult(
        archetype=result.archetype,
        colors=result.colors,
        target_size=result.target_size,
        main_count=result.main_count,
        lands=result.lands,
        target_lands=result.target_lands,
        needs=[NeedOut(code=n.code, have=n.have, need=n.need, role=n.role) for n in result.needs],
        add=[
            AddOut(
                name=a.card.name,
                mana_cost=a.card.mana_cost,
                mana_value=a.card.mana_value,
                type_line=a.card.type_line,
                scryfall_oracle_id=a.card.scryfall_oracle_id,
                functions=sorted(a.functions),
                score=a.score,
                reasons=[ReasonOut(code=r.code, value=r.value) for r in a.reasons],
                price_eur=prices.get(a.card.name),
                produces=land_colors(a.card),
                owned=None if collection is None else collection.get(a.card.name, 0),
            )
            for a in result.add
        ],
        cut=[
            CutOut(
                name=c.card.name,
                quantity=c.quantity,
                reasons=[ReasonOut(code=r.code, value=r.value) for r in c.reasons],
            )
            for c in result.cut
        ],
    )
