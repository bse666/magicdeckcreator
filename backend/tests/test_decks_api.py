from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.importer import load_file
from app.db import get_session
from app.main import create_app

FIXTURE = Path(__file__).parent / "fixtures" / "AtomicCards.sample.json"


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    await load_file(sessionmaker, FIXTURE)
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client


pytestmark = pytest.mark.anyio


async def test_deck_lifecycle(client: TestClient) -> None:
    created = client.post(
        "/api/decks",
        json={
            "name": "Burn",
            "format": "modern",
            "decklist": "4 lightning bolt\n4 Delver of Secrets\n\nSideboard\n2 Fire // Ice\n",
        },
    )
    assert created.status_code == 201, created.text
    deck = created.json()
    token, deck_id = deck["edit_token"], deck["id"]
    assert {(c["name"], c["quantity"], c["board"]) for c in deck["cards"]} == {
        ("Lightning Bolt", 4, "main"),
        ("Delver of Secrets // Insectile Aberration", 4, "main"),
        ("Fire // Ice", 2, "side"),
    }
    validation = deck["validation"]
    assert validation["legal"] is False
    assert validation["main_count"] == 8
    assert {"code": "main_too_small", "card": None, "count": 8, "limit": 60} in validation["issues"]

    read = client.get(f"/api/decks/{deck_id}").json()
    assert "edit_token" not in read
    assert read["decklist"].startswith("4 Delver of Secrets // Insectile Aberration")

    update = {
        "name": "Big Burn",
        "format": "modern",
        "cards": [
            {"name": "Lightning Bolt", "quantity": 4},
            {"name": "Shivan Dragon", "quantity": 1},
        ],
    }
    assert client.put(f"/api/decks/{deck_id}", json=update).status_code == 403
    assert (
        client.put(
            f"/api/decks/{deck_id}", json=update, headers={"X-Edit-Token": "nope"}
        ).status_code
        == 403
    )
    updated = client.put(f"/api/decks/{deck_id}", json=update, headers={"X-Edit-Token": token})
    assert updated.status_code == 200
    issues = updated.json()["validation"]["issues"]
    assert {"code": "banned", "card": "Shivan Dragon", "count": None, "limit": None} in issues

    listed = client.get("/api/decks", params={"ids": [deck_id]}).json()
    assert [(d["name"], d["main_count"]) for d in listed] == [("Big Burn", 5)]

    assert client.delete(f"/api/decks/{deck_id}").status_code == 403
    assert (
        client.delete(f"/api/decks/{deck_id}", headers={"X-Edit-Token": token}).status_code == 204
    )
    assert client.get(f"/api/decks/{deck_id}").status_code == 404


async def test_rejects_unknown_cards_and_formats(client: TestClient) -> None:
    unknown = client.post(
        "/api/decks", json={"name": "X", "format": "modern", "decklist": "4 Not A Card\n"}
    )
    assert unknown.status_code == 422
    assert unknown.json()["detail"] == {"code": "unknown_cards", "cards": ["Not A Card"]}

    bad_format = client.post("/api/decks", json={"name": "X", "format": "chess", "cards": []})
    assert bad_format.json()["detail"] == {"code": "unknown_format"}

    bad_line = client.post(
        "/api/decks", json={"name": "X", "format": "modern", "decklist": "Lightning Bolt"}
    )
    assert bad_line.json()["detail"]["code"] == "decklist_line"


async def test_export_download(client: TestClient) -> None:
    created = client.post(
        "/api/decks",
        json={"name": "Burn", "format": "modern", "decklist": "4 Lightning Bolt\n\n2 Fire // Ice"},
    ).json()
    response = client.get(f"/api/decks/{created['id']}/export", params={"format": "cockatrice"})
    assert response.status_code == 200
    assert response.headers["content-disposition"] == 'attachment; filename="Burn.cod"'
    assert '<card number="2" name="Fire // Ice"/>' in response.text
    bad = client.get(f"/api/decks/{created['id']}/export", params={"format": "nope"})
    assert bad.json()["detail"] == {"code": "unknown_export_format"}


async def test_decklists_may_use_printed_names_in_other_languages(client: TestClient) -> None:
    created = client.post(
        "/api/decks",
        json={"name": "Deutsch", "format": "modern", "decklist": "4 blitzschlag\n"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["cards"][0]["name"] == "Lightning Bolt"
