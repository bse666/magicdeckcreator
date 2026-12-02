"""HTTP API for the optional Claude assistant."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.builder.analysis import Overview
from app.config import get_settings
from app.db import get_session
from app.llm.assistant import Assistant, AssistantError, Language, get_assistant
from app.llm.ratelimit import RateLimit
from app.themes.api import SuggestionOut
from app.themes.catalog import load_themes
from app.themes.index import get_card_index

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
async def game_plan(claude: Claude, request: PlanRequest) -> PlanResult:
    """Explain how to play a deck, based on the rule-based overview."""
    if len(request.overview.model_dump_json()) > MAX_OVERVIEW_JSON:
        raise HTTPException(status_code=422, detail={"code": "overview_too_large"})
    try:
        answer = await claude.game_plan(request.overview, request.language)
    except AssistantError as error:
        raise _failed(error) from error
    return PlanResult(paragraphs=[p.strip() for p in answer.paragraphs if p.strip()])
