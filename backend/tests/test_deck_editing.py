"""Suggestions while editing a deck, and decks that remember their collection."""

from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.builder.edit import change_tags, suggest_edits
from app.themes.matching import IndexedCard, Tag
from tests.test_builder import CARDS, MODERN, THEMES, indexed, spec
from tests.test_collection_scenarios import seeded_client

BY_NAME = {c.name: c for c in CARDS}
LORD = indexed(spec("Goblin Lord", "Other Goblins get +1/+1.", "R", 3, subtypes=["Goblin"]))


def deck(*pairs: tuple[str, int]) -> list[tuple[IndexedCard, int]]:
    return [(BY_NAME[name], n) for name, n in pairs]


def test_change_tags_take_the_creature_types_a_card_cares_about() -> None:
    assert Tag("type", "Goblin") in change_tags(LORD, THEMES)
    assert change_tags(BY_NAME["Bear 0"], THEMES) == []


def test_small_deck_needs_cards_and_gets_theme_and_role_suggestions() -> None:
    main = deck(("Goblin 0", 4), ("Goblin 1", 4), ("Mountain", 10))
    result = suggest_edits(main, [], [Tag("type", "Goblin")], THEMES, CARDS, MODERN, "aggro")
    assert result.colors == ["R"]
    assert result.main_count == 18
    codes = {n.code for n in result.needs}
    assert "cards_missing" in codes
    names = [a.card.name for a in result.add]
    assert names[0] == "Goblin Lord"
    assert "Goblin 0" not in names
    assert all(set(a.card.color_identity) <= {"R"} for a in result.add)
    assert "Banned Goblin" not in names
    # The deck lacks removal, so burn spells are suggested for that reason.
    assert any(r.code == "role" and r.value == "removal" for a in result.add for r in a.reasons)
    assert result.cut == []


def test_added_card_brings_synergy_suggestions() -> None:
    main = [*deck(("Bear 0", 4), ("Mountain", 10)), (LORD, 1)]
    result = suggest_edits(main, [], [], THEMES, CARDS, MODERN, "aggro", changed=[LORD])
    synergy = [a for a in result.add if any(r.code == "synergy" for r in a.reasons)]
    assert synergy
    assert synergy[0].card.name.startswith("Goblin")
    assert all(r.value == "Goblin Lord" for a in synergy for r in a.reasons if r.code == "synergy")


def test_big_deck_gets_cut_suggestions() -> None:
    main = deck(
        *[(f"Goblin {i}", 4) for i in range(10)],
        ("Dragon 0", 2),
        ("Mountain", 30),
    )
    result = suggest_edits(main, [], [Tag("type", "Goblin")], THEMES, CARDS, MODERN, "aggro")
    assert result.main_count == 72
    assert any(n.code == "cards_over" for n in result.needs)
    assert any(n.code == "lands_over" for n in result.needs)
    cut_names = [c.card.name for c in result.cut]
    assert cut_names[0] == "Mountain"
    assert "Dragon 0" in cut_names


def test_collection_limits_or_prefers_owned_cards() -> None:
    main = deck(("Goblin 0", 4), ("Mountain", 10))
    owned = {"Goblin 5": 2, "Shock 1": 4}
    strict = suggest_edits(
        main, [], [Tag("type", "Goblin")], THEMES, CARDS, MODERN, "aggro", owned=owned
    )
    assert {a.card.name for a in strict.add} <= set(owned)
    open_ = suggest_edits(
        main, [], [Tag("type", "Goblin")], THEMES, CARDS, MODERN, "aggro", preferred=owned
    )
    assert len(open_.add) > len(strict.add)
    assert open_.add[0].card.name in owned


pytestmark = pytest.mark.anyio


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    async for test_client in seeded_client(sessionmaker):
        yield test_client


async def test_edit_suggestions_api(client: TestClient) -> None:
    response = client.post(
        "/api/builder/edit-suggestions",
        json={
            "format": "modern",
            "cards": [
                {"name": "Goblin 0", "quantity": 4},
                {"name": "Mountain", "quantity": 12},
                {"name": "Unknown Card", "quantity": 1},
            ],
            "tags": [{"kind": "type", "value": "Goblin"}],
            "changed": ["Goblin 0"],
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["main_count"] == 16
    assert result["target_size"] == 60
    assert {"code": "cards_missing", "have": 16, "need": 60, "role": None} in result["needs"]
    assert result["add"]
    assert all(a["owned"] is None for a in result["add"])

    bad = client.post("/api/builder/edit-suggestions", json={"format": "limited", "cards": []})
    assert bad.status_code == 422


async def test_deck_remembers_collection_and_marks_owned_copies(client: TestClient) -> None:
    collection = client.post(
        "/api/collections", json={"name": "Mine", "text": "2 Goblin 0\n4 Goblin 1"}
    ).json()
    created = client.post(
        "/api/decks",
        json={
            "name": "Goblins",
            "format": "modern",
            "cards": [
                {"name": "Goblin 0", "quantity": 4},
                {"name": "Goblin 2", "quantity": 4},
                {"name": "Mountain", "quantity": 20},
            ],
            "collection_id": collection["id"],
            "suggest_unowned": True,
        },
    )
    assert created.status_code == 201, created.text
    deck = created.json()
    assert deck["collection_id"] == collection["id"]
    assert deck["collection_name"] == "Mine"
    assert deck["suggest_unowned"] is True
    owned = {c["name"]: c["owned"] for c in deck["cards"]}
    assert owned == {"Goblin 0": 2, "Goblin 2": 0, "Mountain": 20}

    headers = {"X-Edit-Token": deck["edit_token"]}
    body = {"name": "Goblins", "format": "modern", "cards": [{"name": "Goblin 0", "quantity": 1}]}
    kept = client.put(f"/api/decks/{deck['id']}", json=body, headers=headers).json()
    assert kept["collection_id"] == collection["id"]
    assert kept["suggest_unowned"] is True
    cleared = client.put(
        f"/api/decks/{deck['id']}", json={**body, "collection_id": None}, headers=headers
    ).json()
    assert cleared["collection_id"] is None
    assert cleared["cards"][0]["owned"] is None

    missing = client.put(
        f"/api/decks/{deck['id']}",
        json={**body, "collection_id": "00000000-0000-0000-0000-000000000000"},
        headers=headers,
    )
    assert missing.status_code == 404

    suggestions = client.post(
        "/api/builder/edit-suggestions",
        json={
            "format": "modern",
            "cards": [{"name": "Goblin 0", "quantity": 4}],
            "tags": [{"kind": "type", "value": "Goblin"}],
            "collection": collection["id"],
        },
    ).json()
    assert [a["name"] for a in suggestions["add"]] == ["Goblin 1"]
    assert suggestions["add"][0]["owned"] == 4
