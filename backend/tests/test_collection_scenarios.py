"""Edge cases of building decks from collections (API level).

The card pool and collections are synthetic; see ``fixtures/manabox-collection.sample.csv``
for a ManaBox-style export.
"""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.builder.build import Budget, BuiltDeck, Pick
from app.builder.roles import functions
from app.cards.models import Card
from app.db import get_session
from app.main import create_app
from app.themes.index import reset_card_index
from tests.test_builder import indexed, spec
from tests.test_collections import MANABOX_SAMPLE
from tests.test_commander import commander_specs

pytestmark = pytest.mark.anyio

GOBLIN = [{"kind": "type", "value": "Goblin"}]


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    async for test_client in seeded_client(sessionmaker):
        yield test_client


async def seeded_client(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[TestClient]:
    """An app client with the synthetic card pool (modern and commander legal)."""
    reset_card_index()
    async with sessionmaker() as session:
        for values in commander_specs():
            values = {k: v for k, v in values.items() if k != "scryfall_oracle_id"}
            banned = values["name"] == "Banned Goblin"
            values["legalities"] = {
                "modern": "Banned" if banned else "Legal",
                "commander": "Banned" if banned else "Legal",
            }
            if values["name"] == "Goblin 0":
                values["foreign_names"] = {"German": "Goblin Null"}
            session.add(Card(layout="normal", **values))
        await session.commit()
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client
    reset_card_index()


def _collection(client: TestClient, text: str, name: str = "Mine") -> str:
    response = client.post("/api/collections", json={"name": name, "text": text})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _build(client: TestClient, collection: str, **extra: Any) -> Any:
    return client.post(
        "/api/builder/decks",
        json={
            "tags": GOBLIN,
            "format": "modern",
            "archetypes": ["aggro"],
            "collection": collection,
            **extra,
        },
    )


async def test_empty_or_unknown_only_collection(client: TestClient) -> None:
    empty = _collection(client, "")
    unknown = _collection(client, "3 No Such Card\nGoblin Token\n")
    for collection in (empty, unknown):
        response = _build(client, collection)
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "no_cards_in_collection"
        commander = _build(client, collection, format="commander")
        assert commander.status_code == 422
        assert commander.json()["detail"]["code"] == "no_commander_in_collection"
        # Suggesting unowned cards builds a full deck from the whole pool.
        suggested = _build(client, collection, suggest_unowned=True)
        assert suggested.status_code == 200, suggested.text
        variant = suggested.json()["variants"][0]
        assert variant["unowned_cards"] == sum(
            c["quantity"] for c in variant["cards"] if not c["type_line"].startswith("Basic")
        )


async def test_collection_with_only_lands_or_illegal_cards(client: TestClient) -> None:
    for text in ("20 Mountain\n4 Volcanic Spire", "4 Banned Goblin"):
        response = _build(client, _collection(client, text))
        assert response.status_code == 422, text
        assert response.json()["detail"]["code"] == "no_cards_in_collection"


async def test_colors_without_owned_cards(client: TestClient) -> None:
    collection = _collection(client, "4 Goblin 0\n4 Goblin 1")
    response = _build(client, collection, colors=["G"])
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "no_cards_in_collection"


async def test_small_collection_and_no_matching_cards(client: TestClient) -> None:
    # Only blue cards, Goblin tags: still a legal 60-card deck, padded with basics.
    collection = _collection(client, "2 Divination 0\n4 Cancel 1")
    response = _build(client, collection)
    assert response.status_code == 200, response.text
    variant = response.json()["variants"][0]
    cards = {c["name"]: c["quantity"] for c in variant["cards"]}
    assert cards["Divination 0"] == 2 and cards["Cancel 1"] == 4
    assert sum(cards.values()) == 60
    assert variant["stats"]["theme_cards"] == 0
    assert variant["missing_cards"] == variant["stats"]["lands"] - 21 > 0
    assert variant["validation"]["legal"]


async def test_switching_updating_and_deleting_collections(client: TestClient) -> None:
    first = _collection(client, "4 Goblin 0\n4 Goblin 1\n4 Goblin Lord", "A")
    second = _collection(client, "4 Goblin 2\n4 Goblin 3", "B")

    def names(collection: str) -> set[str]:
        variant = _build(client, collection).json()["variants"][0]
        return {c["name"] for c in variant["cards"]} - {"Mountain"}

    assert names(first) == {"Goblin 0", "Goblin 1", "Goblin Lord"}
    assert names(second) == {"Goblin 2", "Goblin 3"}

    # The decks follow imports into the collection (add and replace).
    token = client.post("/api/collections", json={"name": "C", "text": "4 Goblin 4"}).json()
    url = f"/api/collections/{token['id']}"
    headers = {"X-Edit-Token": token["edit_token"]}
    assert names(token["id"]) == {"Goblin 4"}
    client.put(url, json={"text": "4 Goblin 5", "mode": "add"}, headers=headers)
    assert names(token["id"]) == {"Goblin 4", "Goblin 5"}
    client.put(url, json={"text": "4 Goblin 6", "mode": "replace"}, headers=headers)
    assert names(token["id"]) == {"Goblin 6"}

    # A deleted collection is reported everywhere instead of silently using all cards.
    assert client.delete(url, headers=headers).status_code == 204
    for path, body in (
        ("/api/builder/decks", {"tags": GOBLIN, "format": "modern"}),
        ("/api/builder/alternatives", {"format": "modern", "card": "Goblin 0"}),
        ("/api/themes/match", {"tags": GOBLIN, "format": "modern"}),
        ("/api/themes/related", {"tags": GOBLIN, "format": "modern"}),
    ):
        response = client.post(path, json={**body, "collection": token["id"]})
        assert response.status_code == 404, path
        assert response.json()["detail"]["code"] == "collection_not_found"


async def test_commander_from_collection(client: TestClient) -> None:
    owned = "1 Krenko Test\n" + "\n".join(f"1 Goblin {i}" for i in range(12))
    collection = _collection(client, owned)
    response = _build(client, collection, format="commander")
    assert response.status_code == 200, response.text
    body = response.json()
    assert [o["name"] for o in body["commander_options"]] == ["Krenko Test"]
    variant = body["variants"][0]
    assert sum(c["quantity"] for c in variant["cards"]) == 100
    for card in variant["cards"]:
        if not card["type_line"].startswith("Basic"):
            assert card["quantity"] == 1

    not_owned = _build(client, collection, format="commander", commander="Izzet Boss")
    assert not_owned.status_code == 422
    assert not_owned.json()["detail"]["code"] == "commander_not_owned"
    # With suggestions, the unowned commander is allowed and marked.
    suggested = _build(
        client, collection, format="commander", commander="Izzet Boss", suggest_unowned=True
    )
    assert suggested.status_code == 200, suggested.text
    leader = suggested.json()["variants"][0]["cards"][0]
    assert (leader["name"], leader["board"], leader["missing"]) == ("Izzet Boss", "commander", 1)
    # Owned commanders are offered first.
    options = _build(client, collection, format="commander", suggest_unowned=True).json()
    assert options["commander_options"][0]["name"] == "Krenko Test"


async def test_vehicle_commander_from_collection(
    client: TestClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    vehicle = spec("Flagship Test", "Crew 3", "R", 7, type_line="Legendary Artifact — Vehicle")
    vehicle = {k: v for k, v in vehicle.items() if k != "scryfall_oracle_id"}
    vehicle["legalities"] = {"commander": "Legal"}
    async with sessionmaker() as session:
        session.add(Card(layout="normal", power="7", toughness="7", **vehicle))
        await session.commit()
    reset_card_index()
    owned = "1 Flagship Test\n" + "\n".join(f"1 Goblin {i}" for i in range(12))
    collection = _collection(client, owned)
    found = client.get("/api/commanders", params={"q": "flagship", "collection": collection})
    assert [c["name"] for c in found.json()] == ["Flagship Test"]
    response = _build(client, collection, format="commander", commander="Flagship Test")
    assert response.status_code == 200, response.text
    variant = response.json()["variants"][0]
    assert variant["cards"][0]["board"] == "commander"
    assert sum(c["quantity"] for c in variant["cards"]) == 100
    assert variant["validation"]["legal"]


async def test_foils_printings_and_foreign_names_add_up(client: TestClient) -> None:
    text = "Name,Quantity,Foil,Language\nGoblin 0,1,foil,en\nGoblin 0,1,normal,de\n"
    collection = client.post("/api/collections", json={"name": "CSV", "text": text}).json()
    plain = client.post(
        f"/api/collections/{collection['id']}",
        json={"text": "1 Goblin Null", "mode": "add"},
    )
    assert plain.status_code == 405  # updates need PUT and the edit token
    updated = client.put(
        f"/api/collections/{collection['id']}",
        json={"text": "1 Goblin Null\n1 goblin 0", "mode": "add"},
        headers={"X-Edit-Token": collection["edit_token"]},
    ).json()
    assert updated["cards"] == [{"name": "Goblin 0", "quantity": 4}]
    variant = _build(client, updated["id"]).json()["variants"][0]
    assert {c["name"]: c["quantity"] for c in variant["cards"]}["Goblin 0"] == 4


async def test_manabox_sample_in_every_archetype(client: TestClient) -> None:
    collection = _collection(client, MANABOX_SAMPLE.read_text())
    for suggest in (False, True):
        response = _build(
            client, collection, archetypes=["aggro", "midrange", "control"], suggest_unowned=suggest
        )
        assert response.status_code == 200, response.text
        for variant in response.json()["variants"]:
            assert sum(c["quantity"] for c in variant["cards"]) == 60
            assert variant["validation"]["legal"], variant["archetype"]
            if not suggest:
                assert variant["unowned_cards"] == 0


def test_budget_counts_only_cards_still_needed() -> None:
    lord = indexed(spec("Goblin Lord", "", "R", 3, subtypes=["Goblin"]))
    bolt = indexed(spec("Bolt", "", "R", 1, types=["Instant"]))
    deck = BuiltDeck(
        archetype="aggro",
        colors=["R"],
        picks=[
            Pick(lord, 4, functions(lord), None),
            Pick(bolt, 2, functions(bolt), None),
        ],
    )
    prices = {"Goblin Lord": 10.0, "Bolt": 1.0}
    assert Budget(50, prices).total(deck) == 42.0
    owned = Budget(50, prices, {"Goblin Lord": 3})
    assert owned.total(deck) == 12.0
    assert owned.price(lord) == 0.0 and owned.price(bolt) == 1.0
