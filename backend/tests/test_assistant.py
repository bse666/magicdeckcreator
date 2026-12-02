from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.builder.analysis import Overview
from app.cards.models import Card
from app.db import get_session
from app.llm.api import reset_rate_limit
from app.llm.assistant import (
    Assistant,
    AssistantError,
    Interpretation,
    PlanText,
    SuggestedTag,
    get_assistant,
)
from app.llm.ratelimit import RateLimit
from app.main import create_app
from app.themes.catalog import load_themes
from app.themes.index import reset_card_index
from tests.test_builder import pool_specs

pytestmark = pytest.mark.anyio

OVERVIEW = Overview(
    archetype="aggro",
    archetype_inferred=False,
    colors=["R"],
    lands=21,
    spells=39,
    average_mana_value=2.1,
    curve={1: 8, 2: 12, 3: 10, 4: 9, 5: 0, 6: 0},
    interaction={"removal": 8},
    early=["Goblin 0"],
    mid=["Goblin Lord"],
    late=[],
    key_cards=["Goblin Lord"],
    synergies=[],
    keep_lands_min=2,
    keep_lands_max=3,
)


class FakeMessages:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def fake_assistant(messages: FakeMessages) -> Assistant:
    client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    return Assistant(cast(anthropic.AsyncAnthropic, client), "claude-opus-5-5")


def reply(output: Any, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(stop_reason=stop_reason, stop_details=None, parsed_output=output)


async def test_interpret_sends_catalog_and_options() -> None:
    answer = Interpretation(tags=[SuggestedTag(kind="type", value="Goblin")], explanation="Hi")
    messages = FakeMessages(reply(answer))
    result = await fake_assistant(messages).interpret("goblins!", "de", load_themes().themes)
    assert result == answer
    call = messages.calls[0]
    assert call["output_format"] is Interpretation
    assert call["fallbacks"] == "default"
    assert call["betas"] == ["server-side-fallback-2026-07-01"]
    assert "German" in call["system"]
    assert "<idea>\ngoblins!\n</idea>" in call["messages"][0]["content"]


async def test_refusal_and_errors_raise() -> None:
    refused = FakeMessages(reply(None, "refusal"))
    with pytest.raises(AssistantError, match="refused"):
        await fake_assistant(refused).game_plan(OVERVIEW, "en")
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    failing = FakeMessages(error=anthropic.APIConnectionError(request=request))
    with pytest.raises(AssistantError, match="api_error"):
        await fake_assistant(failing).game_plan(OVERVIEW, "en")


def test_rate_limit_window() -> None:
    limit = RateLimit(2, window=10)
    assert limit.allow("a", now=0) and limit.allow("a", now=1)
    assert not limit.allow("a", now=2)
    assert limit.allow("b", now=2)
    assert limit.allow("a", now=10.5)


def test_disabled_without_key() -> None:
    reset_rate_limit()
    client = TestClient(create_app())
    response = client.post("/api/assistant/game-plan", json={"overview": OVERVIEW.model_dump()})
    assert response.status_code == 404
    assert response.json()["detail"] == {"code": "assistant_disabled"}


@pytest.fixture
def messages() -> FakeMessages:
    return FakeMessages()


@pytest.fixture
async def client(
    sessionmaker: async_sessionmaker[AsyncSession], messages: FakeMessages
) -> AsyncIterator[TestClient]:
    reset_card_index()
    reset_rate_limit()
    async with sessionmaker() as session:
        for values in pool_specs():
            values = {k: v for k, v in values.items() if k != "scryfall_oracle_id"}
            session.add(Card(layout="normal", **values))
        await session.commit()
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_assistant] = lambda: fake_assistant(messages)
    with TestClient(app) as test_client:
        yield test_client
    reset_card_index()
    reset_rate_limit()


async def test_interpret_keeps_only_known_tags(client: TestClient, messages: FakeMessages) -> None:
    messages.response = reply(
        Interpretation(
            tags=[
                SuggestedTag(kind="type", value="goblin"),
                SuggestedTag(kind="theme", value="not-a-theme"),
                SuggestedTag(kind="keyword", value="Flying"),
                SuggestedTag(kind="type", value="Goblin"),
                SuggestedTag(kind="keyword", value="Banding"),
            ],
            explanation="  Goblins that fly.  ",
        )
    )
    response = client.post("/api/assistant/interpret", json={"idea": "flying goblins"})
    assert response.status_code == 200
    body = response.json()
    assert [(t["kind"], t["value"]) for t in body["tags"]] == [
        ("type", "Goblin"),
        ("keyword", "Flying"),
    ]
    assert body["tags"][0]["card_count"] == 14
    assert body["explanation"] == "Goblins that fly."


async def test_game_plan_and_failures(client: TestClient, messages: FakeMessages) -> None:
    messages.response = reply(PlanText(paragraphs=["Attack early.", " "]))
    body = {"overview": OVERVIEW.model_dump(), "language": "de"}
    response = client.post("/api/assistant/game-plan", json=body)
    assert response.json() == {"paragraphs": ["Attack early."]}
    messages.response = reply(None, "refusal")
    refused = client.post("/api/assistant/game-plan", json=body)
    assert refused.status_code == 502
    assert refused.json()["detail"] == {"code": "assistant_refused"}


async def test_rate_limited(
    client: TestClient, messages: FakeMessages, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.llm.api._limit", RateLimit(1))
    messages.response = reply(PlanText(paragraphs=["Go."]))
    body = {"overview": OVERVIEW.model_dump()}
    assert client.post("/api/assistant/game-plan", json=body).status_code == 200
    limited = client.post("/api/assistant/game-plan", json=body)
    assert limited.status_code == 429
