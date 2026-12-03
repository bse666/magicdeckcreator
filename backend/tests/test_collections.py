from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.models import Card
from app.collections.parse import CollectionFormatError, parse_collection
from app.db import get_session
from app.main import create_app
from app.themes.index import reset_card_index
from tests.test_builder import pool_specs


def test_parse_csv_exports_and_plain_lists() -> None:
    moxfield = (
        '"Count","Tradelist Count","Name","Edition","Condition"\n'
        '"4","0","Lightning Bolt","2xm","NM"\n'
        '"2","0","Lightning Bolt","m10","NM"\n'
        '"1","0","Delver of Secrets","isd","NM"\n'
    )
    assert parse_collection(moxfield) == {"Lightning Bolt": 6, "Delver of Secrets": 1}
    manabox = "Name;Set code;Quantity\nShock;M19;3\n"
    assert parse_collection(manabox) == {"Shock": 3}
    no_quantity = "Card Name,Set\nOpt,XLN\nOpt,DOM\n"
    assert parse_collection(no_quantity) == {"Opt": 2}
    plain = "4 Lightning Bolt (2XM) 117\n2x Shock\nOpt\n\nSideboard\n1 Duress\n"
    assert parse_collection(plain) == {"Lightning Bolt": 4, "Shock": 2, "Opt": 1, "Duress": 1}
    with pytest.raises(CollectionFormatError):
        parse_collection("4\n")


pytestmark = pytest.mark.anyio


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    reset_card_index()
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
    with TestClient(app) as test_client:
        yield test_client
    reset_card_index()


async def test_collection_lifecycle(client: TestClient) -> None:
    created = client.post(
        "/api/collections",
        json={"name": "Binder", "text": "4 goblin 0\n2 Goblin 0\n1 Nope\n3 Shock 1"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    token = body["edit_token"]
    assert body["cards"] == [
        {"name": "Goblin 0", "quantity": 6},
        {"name": "Shock 1", "quantity": 3},
    ]
    assert (body["card_count"], body["unique_count"], body["unknown"]) == (9, 2, ["Nope"])
    url = f"/api/collections/{body['id']}"
    assert client.get(url).json()["card_count"] == 9
    assert client.put(url, json={"name": "x"}).status_code == 403
    added = client.put(
        url, json={"text": "1 Shock 1\n2 Bear 0", "mode": "add"}, headers={"X-Edit-Token": token}
    ).json()
    assert {c["name"]: c["quantity"] for c in added["cards"]} == {
        "Bear 0": 2,
        "Goblin 0": 6,
        "Shock 1": 4,
    }
    replaced = client.put(
        url, json={"text": "Bear 1", "name": "New"}, headers={"X-Edit-Token": token}
    ).json()
    assert (replaced["name"], replaced["cards"]) == ("New", [{"name": "Bear 1", "quantity": 1}])
    bad = client.put(url, json={"text": "12\n"}, headers={"X-Edit-Token": token})
    assert bad.json()["detail"]["code"] == "collection_line"
    assert client.delete(url, headers={"X-Edit-Token": token}).status_code == 204
    assert client.get(url).status_code == 404


async def test_build_only_from_owned_cards(client: TestClient) -> None:
    owned = {f"Goblin {i}": 2 for i in range(12)} | {"Goblin Lord": 1, "Shock 0": 4}
    text = "\n".join(f"{n} {name}" for name, n in owned.items())
    collection = client.post("/api/collections", json={"name": "Mine", "text": text}).json()
    built = client.post(
        "/api/builder/decks",
        json={
            "tags": [{"kind": "type", "value": "Goblin"}],
            "format": "modern",
            "archetypes": ["aggro"],
            "collection": collection["id"],
        },
    )
    assert built.status_code == 200, built.text
    variant = built.json()["variants"][0]
    assert variant["missing_cards"] > 0
    cards = variant["cards"]
    for card in cards:
        if card["name"] != "Mountain":
            assert card["quantity"] <= owned[card["name"]], card
    assert sum(c["quantity"] for c in cards) == 60

    alternatives = client.post(
        "/api/builder/alternatives",
        json={"format": "modern", "card": "Goblin 0", "collection": collection["id"]},
    ).json()["alternatives"]
    assert alternatives and all(a["name"] in owned for a in alternatives)
    missing = client.post(
        "/api/builder/decks",
        json={
            "tags": [{"kind": "type", "value": "Goblin"}],
            "format": "modern",
            "collection": "00000000-0000-0000-0000-000000000000",
        },
    )
    assert missing.status_code == 404


async def test_collection_summaries(client: TestClient) -> None:
    first = client.post("/api/collections", json={"name": "A", "text": "2 Shock 0"}).json()
    response = client.get(
        "/api/collections",
        params=[("ids", first["id"]), ("ids", "00000000-0000-0000-0000-000000000000")],
    )
    assert [(c["name"], c["card_count"]) for c in response.json()] == [("A", 2)]
    assert "cards" not in response.json()[0]
