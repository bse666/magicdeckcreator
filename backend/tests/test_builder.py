from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.builder.build import Budget, alternatives, build_decks, choose_colors
from app.builder.roles import functions
from app.cards.models import Card, ScryfallCard
from app.cards.prices import reset_prices
from app.db import get_session
from app.formats.rules import get_rules
from app.main import create_app
from app.themes.catalog import load_themes
from app.themes.index import reset_card_index
from app.themes.matching import IndexedCard, Tag, rank_cards

THEMES = {t.id: t for t in load_themes().themes}
BASICS = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}


def spec(name: str, text: str, color: str, mv: int, **fields: Any) -> dict[str, Any]:
    types = fields.pop("types", ["Creature"])
    values: dict[str, Any] = {
        "name": name,
        "oracle_text": text,
        "mana_cost": "{" + color + "}" * 1 + "{1}" * max(mv - 1, 0) if color else f"{{{mv}}}",
        "mana_value": float(mv),
        "type_line": " ".join(types),
        "color_identity": [color] if color else [],
        "types": types,
        "subtypes": [],
        "keywords": [],
        "legalities": {"modern": "Legal"},
        "edhrec_rank": None,
        "scryfall_oracle_id": None,
    }
    values.update(fields)
    return values


def pool_specs() -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    for i in range(12):
        mv = 1 + i % 4
        specs.append(spec(f"Goblin {i}", "Haste", "R", mv, subtypes=["Goblin"]))
    specs.append(spec("Goblin Lord", "Other Goblins get +1/+1.", "R", 3, subtypes=["Goblin"]))
    for i in range(10):
        specs.append(
            spec(
                f"Shock {i}",
                "CARDNAME deals 2 damage to any target.",
                "R",
                1 + i % 3,
                types=["Instant"],
            )
        )
    for i in range(10):
        specs.append(spec(f"Bear {i}", "", "R", 2 + i % 3))
    for i in range(8):
        specs.append(spec(f"Divination {i}", "Draw two cards.", "U", 3, types=["Sorcery"]))
        specs.append(spec(f"Cancel {i}", "Counter target spell.", "U", 3, types=["Instant"]))
    for i in range(6):
        specs.append(spec(f"Dragon {i}", "Flying", "R", 5 + i % 2, keywords=["Flying"]))
    specs.append(spec("Wrath", "Destroy all creatures.", "W", 4, types=["Sorcery"]))
    specs.append(
        spec("Banned Goblin", "", "R", 1, subtypes=["Goblin"], legalities={"modern": "Banned"})
    )
    specs.append(
        spec(
            "Volcanic Spire",
            "{T}: Add {U} or {R}.",
            "",
            0,
            types=["Land"],
            type_line="Land",
            color_identity=["U", "R"],
        )
    )
    for color, name in BASICS.items():
        specs.append(
            spec(
                name,
                f"({{T}}: Add {{{color}}}.)",
                "",
                0,
                types=["Land"],
                type_line=f"Basic Land — {name}",
                color_identity=[color],
            )
        )
    return specs


def indexed(values: dict[str, Any]) -> IndexedCard:
    values = dict(values)
    return IndexedCard.build(
        name=values.pop("name"), oracle_text=values.pop("oracle_text"), **values
    )


CARDS = [indexed(s) for s in pool_specs()]
_modern = get_rules("modern")
assert _modern is not None
MODERN = _modern


def test_functions() -> None:
    by_name = {c.name: functions(c) for c in CARDS}
    assert by_name["Shock 0"] == {"removal"}
    assert by_name["Cancel 0"] == {"counter"}
    assert by_name["Divination 0"] == {"draw"}
    assert by_name["Wrath"] == {"sweeper"}
    assert by_name["Dragon 0"] == {"creature", "threat"}


def test_choose_colors_follows_theme_cards() -> None:
    ranked = rank_cards(CARDS, [Tag("type", "Goblin")], THEMES)
    assert choose_colors(ranked) == ["R"]


def test_builds_legal_sixty_card_decks_per_archetype() -> None:
    colors, decks = build_decks([Tag("type", "Goblin")], THEMES, CARDS, "modern", MODERN)
    assert colors == ["R"]
    assert [d.archetype for d in decks] == ["aggro", "midrange", "control"]
    for deck in decks:
        assert deck.card_count == 60
        names = {p.card.name for p in deck.picks}
        assert "Banned Goblin" not in names
        assert all(p.quantity <= 4 for p in deck.picks)
        assert all(set(p.card.color_identity) <= {"R"} for p in deck.picks)
        assert set(deck.basics) == {"Mountain"}
    aggro, _midrange, control = decks
    assert "Goblin Lord" in {p.card.name for p in aggro.picks}
    assert max(p.card.mana_value for p in aggro.picks) <= 4
    assert sum(aggro.basics.values()) == 21
    assert sum(control.basics.values()) == 26
    dragons = sum(p.quantity for p in control.picks if p.card.name.startswith("Dragon"))
    assert dragons >= 2
    assert all(p.quantity <= 2 for p in control.picks if p.card.mana_value >= 5)


def test_two_colors_get_dual_lands_and_split_basics() -> None:
    _, decks = build_decks(
        [Tag("type", "Goblin")],
        THEMES,
        CARDS,
        "modern",
        MODERN,
        colors=["U", "R"],
        archetypes=["control"],
    )
    control = decks[0]
    assert control.card_count == 60
    names = {p.card.name: p.quantity for p in control.picks}
    assert names["Volcanic Spire"] == 4
    assert set(control.basics) == {"Island", "Mountain"}
    assert any(n.startswith("Cancel") for n in names)


PRICES = {"Goblin Lord": 40.0, **{f"Goblin {i}": 3.0 for i in range(12)}, "Volcanic Spire": 9.0}


def test_budget_drops_expensive_cards() -> None:
    _, free = build_decks(
        [Tag("type", "Goblin")], THEMES, CARDS, "modern", MODERN, archetypes=["aggro"]
    )
    budget = Budget(20.0, PRICES)
    assert budget.total(free[0]) > 20
    _, cheap = build_decks(
        [Tag("type", "Goblin")],
        THEMES,
        CARDS,
        "modern",
        MODERN,
        archetypes=["aggro"],
        budget=budget,
    )
    deck = cheap[0]
    assert deck.card_count == 60
    assert budget.total(deck) <= 20
    assert "Goblin Lord" not in {p.card.name for p in deck.picks}


def test_cheaper_alternatives_only() -> None:
    lord = next(c for c in CARDS if c.name == "Goblin Lord")
    found = alternatives(
        lord, [], [Tag("type", "Goblin")], THEMES, CARDS, "modern", ["R"], 20, None, (PRICES, 5.0)
    )
    assert found
    assert all(PRICES.get(a.card.name, 99) <= 5.0 for a in found)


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
    reset_prices()


async def test_build_api_budget_and_mana_check(
    client: TestClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    reset_prices()
    async with sessionmaker() as session:
        for name, price in PRICES.items():
            card = await session.scalar(select(Card).where(Card.name == name))
            assert card is not None
            card.scryfall_oracle_id = f"oracle-{name}"
            session.add(ScryfallCard(oracle_id=f"oracle-{name}", price_eur=str(price)))
        await session.commit()
    body = client.post(
        "/api/builder/decks",
        json={
            "tags": [{"kind": "type", "value": "Goblin"}],
            "format": "modern",
            "archetypes": ["aggro"],
            "budget_eur": 20,
        },
    ).json()
    variant = body["variants"][0]
    assert variant["stats"]["price_eur"] <= 20
    assert variant["over_budget"] is False
    mountain = next(c for c in variant["cards"] if c["name"] == "Mountain")
    assert mountain["produces"] == ["R"]
    mana = variant["overview"]["mana"]
    assert mana["lands"] == 21
    assert mana["sources"] == {"R": 21}

    cheaper = client.post(
        "/api/builder/alternatives",
        json={"format": "modern", "card": "Goblin Lord", "cheaper": True, "limit": 20},
    ).json()
    assert cheaper["alternatives"]
    assert all(a["price_eur"] is not None and a["price_eur"] < 40 for a in cheaper["alternatives"])


async def test_build_api_returns_valid_variants(client: TestClient) -> None:
    response = client.post(
        "/api/builder/decks",
        json={"tags": [{"kind": "type", "value": "Goblin"}], "format": "modern"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["colors"] == ["R"]
    assert [v["archetype"] for v in body["variants"]] == ["aggro", "midrange", "control"]
    for variant in body["variants"]:
        assert variant["validation"]["legal"], variant["validation"]
        assert variant["stats"]["lands"] + variant["stats"]["spells"] == 60
    lord = next(c for c in body["variants"][0]["cards"] if c["name"] == "Goblin Lord")
    assert lord["theme"][0]["roles"] == ["member", "payoff"]


async def test_build_api_errors(client: TestClient) -> None:
    unknown = client.post(
        "/api/builder/decks", json={"tags": [{"kind": "type", "value": "Goblin"}], "format": "x"}
    )
    assert unknown.json()["detail"] == {"code": "unknown_format"}


async def test_saved_deck_keeps_tags_and_shows_overview(client: TestClient) -> None:
    built = client.post(
        "/api/builder/decks",
        json={
            "tags": [{"kind": "type", "value": "Goblin"}],
            "format": "modern",
            "archetypes": ["aggro"],
        },
    ).json()
    variant = built["variants"][0]
    overview = variant["overview"]
    assert overview["archetype"] == "aggro"
    assert overview["lands"] == 21
    assert overview["synergies"][0]["payoffs"] == ["Goblin Lord"]
    assert 2 <= overview["keep_lands_min"] <= overview["keep_lands_max"] <= 5

    created = client.post(
        "/api/decks",
        json={
            "name": "Goblins",
            "format": "modern",
            "cards": [{"name": c["name"], "quantity": c["quantity"]} for c in variant["cards"]],
            "tags": [{"kind": "type", "value": "Goblin"}],
            "archetype": "aggro",
        },
    ).json()
    assert created["tags"] == [{"kind": "type", "value": "Goblin"}]
    assert created["overview"]["synergies"][0]["value"] == "Goblin"
    assert created["overview"]["early"]
    # An update without tags keeps them.
    updated = client.put(
        f"/api/decks/{created['id']}",
        headers={"X-Edit-Token": created["edit_token"]},
        json={"name": "Goblins 2", "format": "modern", "decklist": created["decklist"]},
    ).json()
    assert updated["tags"] == created["tags"]
    assert updated["archetype"] == "aggro"
