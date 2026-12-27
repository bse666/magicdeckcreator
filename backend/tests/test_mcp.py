from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.models import Card
from app.config import get_settings
from app.main import create_app
from app.mcp_server.server import create_mcp_server
from app.themes.index import reset_card_index
from tests.test_builder import pool_specs

pytestmark = pytest.mark.anyio


@pytest.fixture
async def server(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[Any]:
    reset_card_index()
    async with sessionmaker() as session:
        for values in pool_specs():
            values = {k: v for k, v in values.items() if k != "scryfall_oracle_id"}
            session.add(Card(layout="normal", **values))
        await session.commit()
    yield create_mcp_server(lambda: sessionmaker)
    reset_card_index()


async def call(server: Any, name: str, **arguments: Any) -> Any:
    result = await server.call_tool(name, arguments)
    assert not result.is_error, result.content
    return result.structured_content


async def test_lists_tools(server: Any) -> None:
    names = {t.name for t in await server.list_tools()}
    assert names == {
        "search_cards",
        "list_formats",
        "list_themes",
        "find_cards",
        "find_commanders",
        "commander_tips",
        "build_deck",
        "explain_synergies",
        "export_deck",
        "external_links",
    }


async def test_build_explain_and_export(server: Any) -> None:
    built = await call(
        server, "build_deck", tags=[{"kind": "type", "value": "Goblin"}], format="modern",
        archetype="aggro",
    )  # fmt: skip
    assert built["validation"]["legal"]
    assert "Goblin Lord" in built["decklist"]
    assert built["overview"]["archetype"] == "aggro"

    explained = await call(
        server,
        "explain_synergies",
        decklist=built["decklist"] + "1 Not A Card\n",
        tags=[{"kind": "type", "value": "Goblin"}],
    )
    assert explained["unknown_cards"] == ["Not A Card"]
    assert explained["overview"]["synergies"][0]["payoffs"] == ["Goblin Lord"]

    exported = await call(
        server, "export_deck", decklist="4 goblin lord\n20 Mountain", format="dec"
    )
    assert "4 Goblin Lord" in exported["result"].splitlines()


async def test_search_formats_and_errors(server: Any) -> None:
    found = await call(server, "search_cards", query="goblin lrd")
    assert found["result"][0]["name"] == "Goblin Lord"
    formats = await call(server, "list_formats")
    assert "modern" in {f["id"] for f in formats["formats"]}
    with pytest.raises(ToolError, match="unknown_format"):
        await server.call_tool(
            "build_deck", {"tags": [{"kind": "type", "value": "Goblin"}], "format": "nope"}
        )
    with pytest.raises(ToolError, match="Unknown cards: Not A Card"):
        await server.call_tool("export_deck", {"decklist": "4 Not A Card"})


def test_http_requires_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_TOKEN", "secret-token")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            assert client.get("/api/health").json()["mcp_enabled"] is True
            body = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            }
            headers = {"Accept": "application/json, text/event-stream"}
            assert client.post("/mcp", json=body, headers=headers).status_code == 401
            wrong = {**headers, "Authorization": "Bearer nope"}
            assert client.post("/mcp", json=body, headers=wrong).status_code == 401
            ok = client.post(
                "/mcp", json=body, headers={**headers, "Authorization": "Bearer secret-token"}
            )
            assert ok.status_code == 200, ok.text
            assert ok.json()["result"]["serverInfo"]["name"] == "MagicDeckCreator"
    finally:
        get_settings.cache_clear()


def test_disabled_without_token() -> None:
    client = TestClient(create_app())
    assert client.get("/api/health").json()["mcp_enabled"] is False
    assert client.post("/mcp", json={}).status_code in (404, 405)


async def test_external_links(server: Any) -> None:
    links = await call(
        server,
        "external_links",
        cards=["goblin lord", "Not A Card"],
        commander="Goblin Lord",
        format="Modern",
    )
    assert links["unknown_cards"] == ["Not A Card"]
    card = links["cards"][0]
    assert card["name"] == "Goblin Lord"
    urls = {link["source"]: link["url"] for link in card["links"]}
    assert urls["EDHREC"] == "https://edhrec.com/cards/goblin-lord"
    assert urls["Scryfall"] == "https://scryfall.com/search?q=%21%22Goblin+Lord%22"
    assert urls["Commander Spellbook"].startswith("https://commanderspellbook.com/search/?q=")
    commander = {link["source"]: link["url"] for link in links["commander"]["links"]}
    assert commander["EDHREC"] == "https://edhrec.com/commanders/goblin-lord"
    formats = {link["source"]: link["url"] for link in links["format"]}
    assert formats["MTGGoldfish"] == "https://www.mtggoldfish.com/metagame/modern"
    assert "does not fetch" in links["note"]
