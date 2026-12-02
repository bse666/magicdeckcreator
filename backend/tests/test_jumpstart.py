import random
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.models import Card
from app.config import Settings
from app.db import get_session
from app.jumpstart.importer import jumpstart_entries, pack_cards, run_jumpstart_import, theme_of
from app.jumpstart.models import JumpstartPack
from app.jumpstart.service import deal
from app.main import create_app
from app.themes.index import reset_card_index
from tests.test_builder import pool_specs

DECK_LIST = {
    "meta": {"version": "5.3.0+20261201", "date": "2026-12-01"},
    "data": [
        {"code": "JMP", "fileName": "Goblins 1_JMP", "name": "Goblins 1",
         "releaseDate": "2020-07-17", "type": "Jumpstart"},
        {"code": "JMP", "fileName": "Goblins 2_JMP", "name": "Goblins 2",
         "releaseDate": "2020-07-17", "type": "Jumpstart"},
        {"code": "JMP", "fileName": "Wizards_JMP", "name": "Wizards",
         "releaseDate": "2020-07-17", "type": "Jumpstart"},
        {"code": "M21", "fileName": "Other_M21", "name": "Other",
         "releaseDate": "2020-07-03", "type": "Planeswalker Deck"},
    ],
}  # fmt: skip


def deck(cards: list[tuple[str, int]]) -> dict[str, Any]:
    return {
        "data": {
            "name": "x",
            "mainBoard": [{"name": n, "count": c, "uuid": "u"} for n, c in cards],
            "sideBoard": [],
        }
    }


DECKS = {
    "Goblins 1_JMP": deck(
        [("Goblin 0", 2), ("Goblin 1", 2), ("Goblin 2", 2), ("Goblin Lord", 1), ("Shock 0", 1),
         ("Mountain", 7), ("Mountain", 1)]
    ),
    "Goblins 2_JMP": deck([("Goblin 3", 2), ("Goblin 4", 2), ("Bear 0", 4), ("Mountain", 8)]),
    "Wizards_JMP": deck([("Divination 0", 2), ("Cancel 0", 2), ("Island", 8)]),
}  # fmt: skip


def mtgjson(calls: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        calls.append(path)
        if path.endswith("/DeckList.json"):
            return httpx.Response(200, json=DECK_LIST)
        if path.endswith("/SetList.json"):
            return httpx.Response(200, json={"data": [{"code": "JMP", "name": "Jumpstart"}]})
        name = path.rsplit("/", 1)[-1].removesuffix(".json")
        if name in DECKS:
            return httpx.Response(200, json=DECKS[name])
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_parsing_helpers() -> None:
    assert theme_of("Goblins 2") == "Goblins"
    assert theme_of("Above the Clouds (3)") == "Above the Clouds"
    assert theme_of("Unicorns") == "Unicorns"
    assert [e["fileName"] for e in jumpstart_entries(DECK_LIST)] == [
        "Goblins 1_JMP",
        "Goblins 2_JMP",
        "Wizards_JMP",
    ]
    assert pack_cards(DECKS["Goblins 1_JMP"]["data"])[-1] == {"name": "Mountain", "count": 8}


def pack(pack_id: int, theme: str) -> JumpstartPack:
    return JumpstartPack(id=pack_id, theme=theme, name=f"{theme} {pack_id}", cards=[], colors=[])


def test_deal_avoids_repeats_and_same_theme() -> None:
    packs = [pack(1, "A"), pack(2, "A"), pack(3, "B"), pack(4, "C")]
    for seed in range(20):
        hands = deal(packs, players=2, per_player=2, rng=random.Random(seed))
        assert all(len({p.theme for p in hand}) == 2 for hand in hands)
    assert len({p.id for hand in hands for p in hand}) == 4
    many = deal(packs, players=5, per_player=2, rng=random.Random(2))
    assert all(len(hand) == 2 for hand in many)


pytestmark = pytest.mark.anyio


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    reset_card_index()
    async with sessionmaker() as session:
        for values in pool_specs():
            values = {k: v for k, v in values.items() if k != "scryfall_oracle_id"}
            session.add(Card(layout="normal", **values))
        await session.commit()
    calls: list[str] = []
    settings = Settings(mtgjson_base_url="https://mtgjson.example/api/v5")
    added = await run_jumpstart_import(sessionmaker, settings, transport=mtgjson(calls))
    assert added == 3
    assert calls.count("/api/v5/DeckList.json") == 1
    assert "/api/v5/decks/Goblins 1_JMP.json" in calls
    # The same MTGJSON version is skipped without downloading packs again.
    calls.clear()
    assert await run_jumpstart_import(sessionmaker, settings, transport=mtgjson(calls)) == 0
    assert calls == ["/api/v5/DeckList.json"]

    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client
    reset_card_index()


async def test_browse_combine_deal_and_export(client: TestClient) -> None:
    products = client.get("/api/jumpstart/products").json()
    assert products == [
        {"code": "JMP", "name": "Jumpstart", "release_date": "2020-07-17",
         "pack_count": 3, "theme_count": 2}
    ]  # fmt: skip
    packs = client.get("/api/jumpstart/packs", params={"product": "JMP"}).json()
    assert [(p["name"], p["theme"], p["colors"], p["card_count"]) for p in packs] == [
        ("Goblins 1", "Goblins", ["R"], 16),
        ("Goblins 2", "Goblins", ["R"], 16),
        ("Wizards", "Wizards", ["U"], 12),
    ]
    ids = [p["id"] for p in packs]

    combined = client.get("/api/jumpstart/combined", params={"packs": ids[:2]}).json()
    assert combined["name"] == "Goblins 1 + Goblins 2"
    assert {"kind": "type", "value": "Goblin"} in combined["tags"]
    assert combined["overview"]["lands"] == 16
    assert combined["overview"]["synergies"][0]["payoffs"] == ["Goblin Lord"]
    assert {"name": "Mountain", "quantity": 16, "mana_cost": "{0}", "type_line":
            "Basic Land — Mountain"} in combined["cards"]  # fmt: skip

    assert client.get("/api/jumpstart/combined", params={"packs": [999]}).status_code == 404
    assert client.get("/api/jumpstart/combined", params={"packs": ids * 2}).status_code == 422

    dealt = client.post(
        "/api/jumpstart/deal", json={"players": ["Ann", "Bo"], "packs_per_player": 1}
    ).json()
    assert [h["player"] for h in dealt] == ["Ann", "Bo"]
    assert all(len(h["packs"]) == 1 for h in dealt)
    none = client.post("/api/jumpstart/deal", json={"players": ["Ann"], "products": ["XYZ"]})
    assert none.json()["detail"] == {"code": "no_packs"}

    export = client.get("/api/jumpstart/export", params={"packs": [ids[0], ids[2]]})
    assert export.headers["content-disposition"].endswith('filename="Goblins_1_Wizards.txt"')
    assert "8 Island\n" in export.text and "8 Mountain\n" in export.text
