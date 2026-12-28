from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.builder.build import (
    UnknownCommanderError,
    build_commander_decks,
    can_lead,
    choose_commanders,
)
from app.cards.models import Card
from app.db import get_session
from app.decks.decklist import Entry, format_decklist, parse_decklist
from app.decks.exports import ExportCard, render_archidekt, render_arena, render_mtgo
from app.decks.validation import validate
from app.formats.commander import can_be_commander
from app.formats.rules import get_rules
from app.main import create_app
from app.themes.index import reset_card_index
from app.themes.matching import Tag, rank_cards
from tests.test_builder import THEMES, indexed, pool_specs, spec

_commander = get_rules("commander")
assert _commander is not None
COMMANDER = _commander


def commander_specs() -> list[dict[str, Any]]:
    specs = pool_specs()
    specs.append(
        spec(
            "Krenko Test",
            "Goblins you control get +1/+1.",
            "R",
            3,
            type_line="Legendary Creature — Goblin Warrior",
            subtypes=["Goblin", "Warrior"],
        )
    )
    specs.append(
        spec(
            "Izzet Boss",
            "Whenever you cast an instant, draw a card.",
            "U",
            4,
            type_line="Legendary Creature — Human Wizard",
            color_identity=["U", "R"],
        )
    )
    specs.append(spec("Plain Legend", "", "R", 2, type_line="Legendary Artifact"))
    for values in specs:
        legal = "Banned" if values["name"] == "Banned Goblin" else "Legal"
        values["legalities"] = {"commander": legal}
    return specs


CARDS = [indexed(s) for s in commander_specs()]


def card(name: str, identity: list[str], type_line: str = "Creature", **fields: Any) -> Card:
    return Card(
        name=name,
        layout="normal",
        type_line=type_line,
        oracle_text=fields.pop("oracle_text", ""),
        color_identity=identity,
        keywords=fields.pop("keywords", []),
        subtypes=fields.pop("subtypes", []),
        legalities=fields.pop("legalities", {"commander": "Legal"}),
    )


def test_which_cards_can_be_commander() -> None:
    grist = "As long as Grist isn't on the battlefield, it's a 1/1 Insect creature."
    allowed = [
        ("Legendary Creature — Goblin", "", "2"),
        ("Legendary Artifact — Vehicle", "Crew 3", "7"),
        ("Legendary Artifact — Spacecraft", "Station", "5"),
        ("Legendary Planeswalker — Grist", grist, None),
        ("Legendary Planeswalker — Daretti", "Daretti can be your commander.", None),
    ]
    refused = [
        ("Creature — Goblin", "", "2"),
        ("Artifact — Vehicle", "Crew 3", "3"),
        ("Legendary Artifact — Spacecraft", "Station", None),
        ("Legendary Artifact", "", None),
        ("Legendary Planeswalker — Jace", "", None),
        ("Artifact // Legendary Creature — God", "", None),
    ]
    assert all(can_be_commander(*card) for card in allowed)
    assert not any(can_be_commander(*card) for card in refused)


def test_decklist_with_commander_section_round_trips() -> None:
    text = "Commander\n1 Krenko Test\n\nDeck\n1 Goblin 0\n30 Mountain\n"
    entries = parse_decklist(text)
    assert Entry("Krenko Test", 1, "commander") in entries
    assert Entry("Mountain", 30, "main") in entries
    assert parse_decklist(format_decklist(entries)) == entries
    # MTGA style without a "Deck" header; companions go to the sideboard.
    entries = parse_decklist("Commander\n1 A\n\n1 B\n\nCompanion\n1 C\n")
    assert [(e.name, e.board) for e in entries] == [
        ("A", "commander"),
        ("B", "main"),
        ("C", "side"),
    ]


def test_exports_put_the_commander_where_clients_expect_it() -> None:
    cards = [
        ExportCard("Krenko Test", 1, "commander"),
        ExportCard("Mountain", 99, "main"),
    ]
    assert render_arena("x", cards).startswith("Commander\n1 Krenko Test\n\nDeck\n99 Mountain")
    assert 'Sideboard="true" Name="Krenko Test"' in render_mtgo("x", cards)
    assert "1x Krenko Test [Commander{top}]" in render_archidekt("x", cards)


def test_commander_validation() -> None:
    cards = {
        "Krenko Test": card("Krenko Test", ["R"], "Legendary Creature — Goblin"),
        "Goblin 0": card("Goblin 0", ["R"]),
        "Divination 0": card("Divination 0", ["U"], "Sorcery"),
        "Mountain": card("Mountain", ["R"], "Basic Land — Mountain"),
        "Banned Goblin": card("Banned Goblin", ["R"], legalities={"commander": "Banned"}),
        "Plain Legend": card("Plain Legend", ["R"], "Legendary Artifact"),
    }

    def check(entries: list[Entry]) -> list[str]:
        return [i.code for i in validate(entries, cards, COMMANDER).issues]

    legal = [Entry("Krenko Test", 1, "commander"), Entry("Goblin 0", 1, "main")]
    legal.append(Entry("Mountain", 98, "main"))
    assert check(legal) == []
    assert check(legal[1:]) == ["main_too_small", "no_commander"]
    assert check([*legal[:2], Entry("Mountain", 99, "main")]) == ["main_too_large"]
    assert check([*legal[:2], Entry("Mountain", 98, "main"), Entry("Goblin 0", 1, "side")]) == [
        "side_too_large",
        "too_many_copies",
    ]
    assert check([*legal[:2], Entry("Mountain", 97, "main"), Entry("Divination 0", 1, "main")]) == [
        "outside_color_identity"
    ]
    assert check(
        [*legal[:2], Entry("Mountain", 97, "main"), Entry("Banned Goblin", 1, "main")]
    ) == ["banned"]
    swapped = [Entry("Plain Legend", 1, "commander"), *legal[1:]]
    assert check(swapped) == ["invalid_commander"]
    # Commander boards are only allowed in commander decks.
    modern = get_rules("modern")
    assert modern is not None
    codes = [i.code for i in validate(legal, cards, modern).issues]
    assert "commander_not_allowed" in codes


def test_commander_pairs() -> None:
    def legend(name: str, identity: list[str], **fields: Any) -> Card:
        return card(name, identity, "Legendary Creature — Human", **fields)

    cards = {
        "A": legend("A", ["W"], keywords=["Partner"], oracle_text="Partner"),
        "B": legend("B", ["U"], keywords=["Partner"], oracle_text="Partner"),
        "C": legend("C", ["B"]),
        "D": legend("D", ["R"], oracle_text="Choose a Background"),
        "E": card("E", ["G"], "Legendary Enchantment — Background", subtypes=["Background"]),
        "Wastes": card("Wastes", [], "Basic Land"),
    }

    def codes(first: str, second: str) -> list[str]:
        entries = [
            Entry(first, 1, "commander"),
            Entry(second, 1, "commander"),
            Entry("Wastes", 98, "main"),
        ]
        return [i.code for i in validate(entries, cards, COMMANDER).issues]

    assert codes("A", "B") == []
    assert codes("A", "C") == ["invalid_commander_pair"]
    assert codes("D", "E") == ["invalid_commander"]  # a Background is no commander itself...
    assert "invalid_commander_pair" not in codes("D", "E")  # ...but pairs with D


def test_choose_commanders_prefers_theme_matches() -> None:
    assert can_lead(next(c for c in CARDS if c.name == "Krenko Test"), "commander")
    assert not can_lead(next(c for c in CARDS if c.name == "Plain Legend"), "commander")
    ranked = rank_cards(CARDS, [Tag("type", "Goblin")], THEMES)
    options = choose_commanders(ranked, CARDS, "commander")
    assert options[0].name == "Krenko Test"
    assert {c.name for c in options} == {"Krenko Test", "Izzet Boss"}
    assert [c.name for c in choose_commanders(ranked, CARDS, "commander", ["U", "R"])] == [
        "Izzet Boss"
    ]


def test_builds_hundred_card_singleton_decks() -> None:
    colors, decks, options = build_commander_decks(
        [Tag("type", "Goblin")], THEMES, CARDS, "commander", COMMANDER
    )
    assert colors == ["R"]
    assert options[0].name == "Krenko Test"
    for deck in decks:
        assert deck.commander is not None and deck.commander.card.name == "Krenko Test"
        assert deck.card_count == 100
        assert all(p.quantity == 1 for p in deck.picks)
        assert "Krenko Test" not in {p.card.name for p in deck.picks}
        assert "Banned Goblin" not in {p.card.name for p in deck.picks}
        assert set(deck.basics) == {"Mountain"}

    colors, decks, _ = build_commander_decks(
        [Tag("type", "Goblin")], THEMES, CARDS, "commander", COMMANDER, commander_name="Izzet Boss"
    )
    assert colors == ["U", "R"]
    assert decks[0].card_count == 100
    names = {p.card.name for p in decks[0].picks}
    assert "Volcanic Spire" in names and "Divination 0" in names
    with pytest.raises(UnknownCommanderError):
        build_commander_decks(
            [Tag("type", "Goblin")],
            THEMES,
            CARDS,
            "commander",
            COMMANDER,
            commander_name="Goblin 0",
        )


pytestmark = pytest.mark.anyio


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    reset_card_index()
    async with sessionmaker() as session:
        for values in commander_specs():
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


async def test_build_and_save_a_commander_deck(client: TestClient) -> None:
    built = client.post(
        "/api/builder/decks",
        json={"tags": [{"kind": "type", "value": "Goblin"}], "format": "commander"},
    )
    assert built.status_code == 200, built.text
    body = built.json()
    assert body["commander_options"][0]["name"] == "Krenko Test"
    variant = body["variants"][1]
    assert variant["validation"]["legal"], variant["validation"]
    assert variant["validation"]["main_count"] == 100
    assert variant["cards"][0] == {
        **variant["cards"][0],
        "name": "Krenko Test",
        "board": "commander",
    }

    created = client.post(
        "/api/decks",
        json={
            "name": "Krenko",
            "format": "commander",
            "cards": [
                {"name": c["name"], "quantity": c["quantity"], "board": c["board"]}
                for c in variant["cards"]
            ],
        },
    )
    assert created.status_code == 201, created.text
    deck = created.json()
    assert deck["validation"]["legal"]
    assert deck["decklist"].startswith("Commander\n1 Krenko Test\n\nDeck\n")
    assert deck["cards"][0]["board"] == "commander"
    arena = client.get(f"/api/decks/{deck['id']}/export", params={"format": "arena"})
    assert arena.text.startswith("Commander\n1 Krenko Test\n")

    other = client.post(
        "/api/builder/decks",
        json={
            "tags": [{"kind": "type", "value": "Goblin"}],
            "format": "commander",
            "commander": "Izzet Boss",
            "archetypes": ["control"],
        },
    ).json()
    assert other["colors"] == ["U", "R"]
    assert other["commander_options"][0]["name"] == "Izzet Boss"
    bad = client.post(
        "/api/builder/decks",
        json={
            "tags": [{"kind": "type", "value": "Goblin"}],
            "format": "commander",
            "commander": "Goblin 0",
        },
    )
    assert bad.status_code == 422
    assert bad.json()["detail"]["code"] == "unknown_commander"


async def test_alternatives_api_suggests_cards_with_the_same_job(client: TestClient) -> None:
    response = client.post(
        "/api/builder/alternatives",
        json={
            "format": "commander",
            "card": "Shock 0",
            "deck": ["Krenko Test", "Shock 1", "Goblin 0"],
            "tags": [{"kind": "type", "value": "Goblin"}],
            "colors": ["R"],
        },
    )
    assert response.status_code == 200, response.text
    names = [a["name"] for a in response.json()["alternatives"]]
    assert names[0].startswith("Shock ")
    assert {"Shock 0", "Shock 1", "Goblin 0", "Banned Goblin"}.isdisjoint(names)
    assert all(not n.startswith(("Divination", "Cancel")) for n in names)
    land = client.post(
        "/api/builder/alternatives",
        json={"format": "commander", "card": "Volcanic Spire", "colors": ["U", "R"]},
    ).json()
    assert land["alternatives"] == []  # basic lands are never suggested
    missing = client.post("/api/builder/alternatives", json={"format": "commander", "card": "Nope"})
    assert missing.status_code == 404


def test_modal_land_cards_do_not_overfill_the_deck() -> None:
    specs = commander_specs()
    specs.append(
        spec(
            "Spell // Land",
            "Draw two cards.",
            "R",
            2,
            types=["Sorcery", "Land"],
            type_line="Sorcery // Land",
            legalities={"commander": "Legal"},
        )
    )
    cards = [indexed(s) for s in specs]
    _, decks, _ = build_commander_decks(
        [Tag("type", "Goblin")], THEMES, cards, "commander", COMMANDER
    )
    for deck in decks:
        assert "Spell // Land" in {p.card.name for p in deck.picks}
        assert deck.card_count == 100
