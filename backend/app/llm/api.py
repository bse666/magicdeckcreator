"""HTTP API for the optional Claude assistant."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.builder.analysis import Overview
from app.builder.build import is_basic, usable
from app.builder.commander import FORMAT_ID, Tip, TipReason, protects
from app.builder.commander_api import TipOut, TipsData, TipsRequest, gather_tips, tip_out
from app.builder.roles import functions
from app.config import get_settings
from app.db import get_session
from app.llm.assistant import (
    Assistant,
    AssistantError,
    CandidateFacts,
    CommanderContext,
    CommanderFacts,
    DeckCardFacts,
    Language,
    RoleFacts,
    ThemeFacts,
    get_assistant,
)
from app.llm.ratelimit import RateLimit
from app.themes.api import SuggestionOut
from app.themes.catalog import load_themes
from app.themes.index import CardIndex, get_card_index
from app.themes.matching import IndexedCard

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/assistant", tags=["assistant"])

Session = Annotated[AsyncSession, Depends(get_session)]
MAX_TAGS = 5
MAX_OVERVIEW_JSON = 20_000

_limit: RateLimit | None = None


def rate_limit() -> RateLimit:
    global _limit
    if _limit is None:
        _limit = RateLimit(get_settings().assistant_requests_per_hour)
    return _limit


def reset_rate_limit() -> None:
    global _limit
    _limit = None


def require_assistant(
    request: Request,
    assistant: Annotated[Assistant | None, Depends(get_assistant)],
    limit: Annotated[RateLimit, Depends(rate_limit)],
) -> Assistant:
    if assistant is None:
        raise HTTPException(status_code=404, detail={"code": "assistant_disabled"})
    client = request.client.host if request.client else "unknown"
    if not limit.allow(client):
        raise HTTPException(status_code=429, detail={"code": "rate_limited"})
    return assistant


Claude = Annotated[Assistant, Depends(require_assistant)]


class InterpretRequest(BaseModel):
    idea: str = Field(min_length=3, max_length=500)
    language: Language = "en"


class InterpretResult(BaseModel):
    tags: list[SuggestionOut]
    explanation: str


class PlanRequest(BaseModel):
    overview: Overview
    language: Language = "en"


class PlanResult(BaseModel):
    paragraphs: list[str]


def _failed(error: AssistantError) -> HTTPException:
    return HTTPException(status_code=502, detail={"code": f"assistant_{error}"})


@router.post("/interpret")
async def interpret(session: Session, claude: Claude, request: InterpretRequest) -> InterpretResult:
    """Turn a free-text deck idea into tags the theme finder understands."""
    themes = load_themes().themes
    try:
        answer = await claude.interpret(request.idea, request.language, themes)
    except AssistantError as error:
        raise _failed(error) from error
    index = await get_card_index(session)
    by_id = {t.id: t for t in themes}
    known = {
        "type": {name.casefold(): (name, n) for name, n in index.subtype_counts.items()},
        "keyword": {name.casefold(): (name, n) for name, n in index.keyword_counts.items()},
    }
    tags: list[SuggestionOut] = []
    for tag in answer.tags:
        if tag.kind == "theme":
            theme = by_id.get(tag.value)
            if theme is None:
                continue
            found = SuggestionOut(
                kind="theme", value=theme.id, label=theme.name, matched=theme.name, card_count=None
            )
        else:
            match = known[tag.kind].get(tag.value.strip().casefold())
            if match is None:
                continue
            name, count = match
            found = SuggestionOut(
                kind=tag.kind, value=name, label=name, matched=name, card_count=count
            )
        if all((t.kind, t.value) != (found.kind, found.value) for t in tags):
            tags.append(found)
    return InterpretResult(tags=tags[:MAX_TAGS], explanation=answer.explanation.strip())


@router.post("/game-plan")
async def game_plan(session: Session, claude: Claude, request: PlanRequest) -> PlanResult:
    """Explain how to play a deck, based on the rule-based overview."""
    if len(request.overview.model_dump_json()) > MAX_OVERVIEW_JSON:
        raise HTTPException(status_code=422, detail={"code": "overview_too_large"})
    commanders: list[CommanderFacts] = []
    if request.overview.commanders:
        index = await get_card_index(session)
        commanders = [
            _commander_facts(index.by_name[note.name])
            for note in request.overview.commanders[:2]
            if note.name in index.by_name
        ]
    try:
        answer = await claude.game_plan(request.overview, request.language, commanders)
    except AssistantError as error:
        raise _failed(error) from error
    return PlanResult(paragraphs=[p.strip() for p in answer.paragraphs if p.strip()])


MAX_PICKS = 12


class CommanderTipsRequest(TipsRequest):
    language: Language = "en"


class AdvisedCard(TipOut):
    # Claude's words on why the card fits.
    explanation: str


class CommanderAdviceResult(BaseModel):
    strategy: str
    picks: list[AdvisedCard]


def _rules_text(card: IndexedCard) -> str:
    return card.text.replace("CARDNAME", card.name)


def _commander_facts(card: IndexedCard) -> CommanderFacts:
    return CommanderFacts(
        name=card.name,
        mana_cost=card.mana_cost,
        mana_value=card.mana_value,
        type_line=card.type_line,
        text=_rules_text(card),
        color_identity=card.color_identity,
    )


def commander_context(data: TipsData) -> CommanderContext:
    """The commander, the deck and the rule-based tips as structured context for Claude."""
    candidates = [
        CandidateFacts(
            name=tip.card.name,
            mana_cost=tip.card.mana_cost,
            type_line=tip.card.type_line,
            text=_rules_text(tip.card),
            group=f"{group.id}:{group.tag.kind}:{group.tag.value}" if group.tag else group.id,
            owned=None if data.collection is None else data.collection.get(tip.card.name, 0),
        )
        for group in data.tips.groups
        for tip in group.tips
    ]
    return CommanderContext(
        commanders=[_commander_facts(c) for c in data.commanders],
        color_identity=data.tips.colors,
        themes=[
            ThemeFacts(kind=t.tag.kind, value=t.tag.value, commander_roles=list(t.roles))
            for t in data.tips.tags
        ],
        deck=[
            DeckCardFacts(name=card.name, quantity=n, functions=sorted(functions(card)))
            for card, n in data.main
        ],
        roles=[
            RoleFacts(role=g.id, have=g.have, need=g.need)
            for g in data.tips.groups
            if g.have is not None and g.need is not None
        ],
        owned_only=data.owned_only,
        candidates=candidates,
    )


def _find_card(name: str, index: CardIndex) -> IndexedCard | None:
    """The card Claude named, also by its front face or in another capitalization."""
    card = index.by_name.get(name.strip())
    if card is not None:
        return card
    wanted = name.strip().casefold()
    return next(
        (
            c
            for c in index.cards
            if wanted in (c.name.casefold(), c.name.casefold().split(" // ")[0])
        ),
        None,
    )


@router.post("/commander-tips")
async def commander_tips(
    session: Session, claude: Claude, request: CommanderTipsRequest
) -> CommanderAdviceResult:
    """Let Claude rank and explain cards for a commander.

    Claude sees the rule-based tips as candidates and may name other cards. Every name is
    checked here: only real cards that are legal, within the color identity, new to the deck
    and allowed by the collection setting are returned."""
    data = await gather_tips(session, request)
    try:
        answer = await claude.commander_tips(commander_context(data), request.language)
    except AssistantError as error:
        raise _failed(error) from error
    known = {tip.card.name: tip for group in data.tips.groups for tip in group.tips}
    identity = set(data.tips.colors)
    taken = {c.name for c in data.commanders} | {card.name for card, _ in data.main}
    picks: list[AdvisedCard] = []
    for pick in answer.picks:
        card = _find_card(pick.name, data.index)
        if (
            card is None
            or card.name in taken
            or is_basic(card)
            or not set(card.color_identity) <= identity
            or not usable(card, FORMAT_ID, data.collection if data.owned_only else None)
        ):
            log.info("Dropped a card Claude suggested: %s", pick.name)
            continue
        taken.add(card.name)
        tip = known.get(card.name)
        if tip is None:
            tip = Tip(card, 0.0, functions(card), [TipReason("protects")] if protects(card) else [])
        picks.append(
            AdvisedCard(**tip_out(tip, data).model_dump(), explanation=pick.reason.strip())
        )
        if len(picks) >= MAX_PICKS:
            break
    return CommanderAdviceResult(strategy=answer.strategy.strip(), picks=picks)
