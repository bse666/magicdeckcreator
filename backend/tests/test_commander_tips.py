from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.builder.build import build_commander_decks, buildable
from app.builder.commander import (
    CommanderTips,
    _useful_land,
    chosen_tags,
    commander_notes,
    commander_tags,
    commander_tips,
    protects,
)
from app.builder.commander_search import CommanderFilter, Range, search_commanders
from app.builder.edit import suggest_edits
from app.builder.roles import functions
from app.cards.models import Card
from app.db import get_session
from app.llm.api import reset_rate_limit
from app.llm.assistant import CommanderAdvice, CommanderPick, PlanText, get_assistant
from app.main import create_app
from app.mcp_server.server import create_mcp_server
from app.themes.index import reset_card_index
from app.themes.matching import IndexedCard, Tag
from tests.test_assistant import FakeMessages, fake_assistant, reply
from tests.test_builder import THEMES, indexed, spec
from tests.test_commander import COMMANDER, commander_specs

LEGAL = {"commander": "Legal"}


def legend(name: str, text: str, color: str, mv: int, **fields: Any) -> dict[str, Any]:
    fields.setdefault("type_line", "Legendary Creature — Goblin")
    fields.setdefault("subtypes", ["Goblin"])
    return spec(name, text, color, mv, legalities=LEGAL, **fields)


def tip_specs() -> list[dict[str, Any]]:
    specs = commander_specs()
    specs.append(
        legend(
            "Boss Maker",
            "{T}: Create X 1/1 red Goblin creature tokens, where X is the number of Goblins"
            " you control.",
            "R",
            4,
            edhrec_rank=50,
        )
    )
    specs.append(legend("Plain Goblin Legend", "Haste", "R", 2, edhrec_rank=10))
    specs.append(spec("Token Drum", "Creature tokens you control get +1/+1.", "R", 3,
                      types=["Enchantment"], legalities=LEGAL))  # fmt: skip
    specs.append(spec("Mind Rock", "{T}: Add {R}.", "", 2, types=["Artifact"],
                      type_line="Artifact", legalities=LEGAL, edhrec_rank=1))  # fmt: skip
    specs.append(spec("Fast Boots", "Equipped creature has haste and shroud.", "", 2,
                      types=["Artifact"], type_line="Artifact — Equipment",
                      subtypes=["Equipment"], legalities=LEGAL))  # fmt: skip
    specs.append(spec("Red Cave", "{T}: Add {R}.", "", 0, types=["Land"], type_line="Land",
                      color_identity=["R"], legalities=LEGAL))  # fmt: skip
    return specs


CARDS = [indexed(s) for s in tip_specs()]
BY_NAME = {c.name: c for c in CARDS}
SUBTYPES = {s for c in CARDS for s in c.subtypes}


def tags_of(name: str) -> dict[Tag, tuple[str, ...]]:
    return {t.tag: t.roles for t in commander_tags(BY_NAME[name], THEMES, SUBTYPES)}


def tips_for(name: str, **options: Any) -> CommanderTips:
    main = [(BY_NAME[n], 1) for n in options.pop("main", [])]
    tags = chosen_tags(commander_tags(BY_NAME[name], THEMES, SUBTYPES), options.pop("tags", None))
    return commander_tips([BY_NAME[name]], main, tags, THEMES, CARDS, **options)


def group_names(result: CommanderTips, group_id: str, value: str | None = None) -> list[str]:
    return [
        t.card.name
        for g in result.groups
        if g.id == group_id and (value is None or (g.tag and g.tag.value == value))
        for t in g.tips
    ]


def test_commander_tags_come_from_the_rules_text() -> None:
    maker = tags_of("Boss Maker")
    assert "enabler" in maker[Tag("theme", "tokens")]
    assert "payoff" in maker[Tag("type", "Goblin")]  # "number of Goblins you control"
    assert tags_of("Izzet Boss") == {Tag("theme", "spells"): ("payoff",)}
    # Nothing in the text: the commander's own creature type.
    assert tags_of("Plain Goblin Legend") == {Tag("type", "Goblin"): ("member",)}


def test_type_words_are_only_matched_as_card_types() -> None:
    card = indexed(legend("X", "Search for a wall. Non-Goblin creatures can't block.", "R", 2))
    names = {t.tag.value for t in commander_tags(card, THEMES, {"Wall", "Elf"})}
    assert names == {"Goblin"}  # only the fallback
    elves = indexed(legend("Y", "Other Elves you control get +1/+1.", "G", 2, subtypes=["Elf"]))
    found = commander_tags(elves, THEMES, {"Elf"})
    assert found[0].tag == Tag("type", "Elf")


def test_commander_tag_strength() -> None:
    lathril = indexed(
        legend(
            "L",
            "Whenever L deals combat damage to a player, create that many 1/1 green Elf Warrior"
            " creature tokens.\nTap ten untapped Elves you control: Each opponent loses 10 life.",
            "G",
            4,
            subtypes=["Elf", "Noble"],
        )
    )
    tags = commander_tags(lathril, THEMES, {"Elf", "Warrior"})
    assert tags[0].tag == Tag("type", "Elf") and "payoff" in tags[0].roles
    assert tags[-1].tag == Tag("type", "Warrior")  # only on the tokens
    sram = indexed(
        legend("S", "Whenever you cast an Aura, Equipment, or Vehicle spell, draw a card.", "W", 2)
    )
    assert {t.tag for t in commander_tags(sram, THEMES, {"Aura", "Equipment", "Vehicle"})} == {
        Tag("theme", "equipment"),
        Tag("type", "Vehicle"),
    }


def test_lands_must_help_the_commanders_colors() -> None:
    def land(text: str) -> IndexedCard:
        return indexed(spec("Some Land", text, "", 0, types=["Land"], type_line="Land"))

    delta = land("{T}, Pay 1 life: Search your library for an Island or Swamp card.")
    orchard = land("{T}: Add one mana of any color that a land an opponent controls could produce.")
    wilds = land("{T}, Sacrifice this land: Search your library for a basic land card.")
    assert _useful_land(delta, {"U", "R"}) and not _useful_land(delta, {"R", "G"})
    assert not _useful_land(delta, {"R"}) and not _useful_land(orchard, {"R"})
    assert _useful_land(orchard, {"R", "G"}) and _useful_land(wilds, {"R"})


def test_blinking_your_own_creature_is_no_removal() -> None:
    blink = "Exile target creature you control, then return it to the battlefield."
    assert "removal" not in functions(indexed(spec("Blink", blink, "W", 1, types=["Instant"])))
    exile = indexed(spec("Banisher", "Exile target creature.", "W", 1, types=["Instant"]))
    assert "removal" in functions(exile)
    double = indexed(spec("A // B // A // B", "", "R", 2))
    assert not buildable(double) and buildable(indexed(spec("A // B", "", "R", 2)))


def test_tips_complement_the_commander_and_say_why() -> None:
    result = tips_for("Boss Maker")
    assert result.colors == ["R"]
    everything = [t for g in result.groups for t in g.tips]
    names = [t.card.name for t in everything]
    assert len(names) == len(set(names))  # every card once
    assert "Boss Maker" not in names and "Banned Goblin" not in names
    assert all(set(t.card.color_identity) <= {"R"} for t in everything)
    assert "Token Drum" in group_names(result, "synergy", "tokens")
    drum = next(t for t in everything if t.card.name == "Token Drum")
    assert ("rewards", Tag("theme", "tokens")) in {(r.code, r.tag) for r in drum.reasons}
    assert group_names(result, "ramp") == ["Mind Rock"]
    assert group_names(result, "protection") == ["Fast Boots"]
    assert group_names(result, "lands") == ["Red Cave"]
    removal = next(g for g in result.groups if g.id == "removal")
    assert removal.have == 0 and (removal.need or 0) >= 8


def test_tips_respect_deck_collection_and_chosen_tags() -> None:
    result = tips_for("Boss Maker", main=["Mind Rock", "Shock 0", "Shock 1"])
    assert "Mind Rock" not in group_names(result, "ramp")
    assert next(g for g in result.groups if g.id == "removal").have == 2

    owned = tips_for("Boss Maker", owned={"Goblin 3": 1, "Shock 4": 2})
    assert {t.card.name for g in owned.groups for t in g.tips} == {"Goblin 3", "Shock 4"}
    preferred = tips_for("Boss Maker", preferred={"Shock 9": 1})
    assert group_names(preferred, "removal")[0] == "Shock 9"

    only_dragons = tips_for("Boss Maker", tags=[Tag("keyword", "Flying")])
    synergy = [g for g in only_dragons.groups if g.id == "synergy"]
    assert [g.tag for g in synergy] == [Tag("keyword", "Flying")]
    assert synergy[0].tips[0].card.name.startswith("Dragon")
    assert synergy[0].tips[0].reasons[0].code == "shares"
    assert not any(g.id == "synergy" for g in tips_for("Boss Maker", tags=[]).groups)


def test_protection() -> None:
    assert protects(BY_NAME["Fast Boots"])
    ward = indexed(spec("W", "Target creature you control gains indestructible.", "W", 1))
    assert protects(ward)
    assert not protects(indexed(spec("H", "Hexproof", "G", 2)))


def test_included_cards_are_in_every_deck() -> None:
    wanted = ["Bear 7", "Red Cave", "Cancel 0", "Not A Card"]
    _, decks, _ = build_commander_decks(
        [Tag("type", "Goblin")], THEMES, CARDS, "commander", COMMANDER,
        commander_name="Boss Maker", include=wanted,
    )  # fmt: skip
    for deck in decks:
        counts = {p.card.name: p.quantity for p in deck.picks}
        assert counts["Bear 7"] == 1 and counts["Red Cave"] == 1
        assert "Cancel 0" not in counts  # outside the color identity
        assert deck.card_count == 100


def test_edit_suggestions_use_the_commander() -> None:
    main = [(BY_NAME["Mountain"], 30)]
    result = suggest_edits(
        main, [BY_NAME["Boss Maker"]], [], THEMES, CARDS, COMMANDER, limit=60, subtypes=SUBTYPES
    )
    drum = next(a for a in result.add if a.card.name == "Token Drum")
    assert ("synergy", "Boss Maker") in {(r.code, r.value) for r in drum.reasons}


def test_commander_notes_for_the_game_plan() -> None:
    main = [(BY_NAME[n], 1) for n in ("Token Drum", "Bear 0", "Goblin Lord", "Boss Maker")]
    (note,) = commander_notes([BY_NAME["Boss Maker"]], main, THEMES, SUBTYPES)
    assert {t.value for t in note.themes} >= {"tokens", "Goblin"}
    assert set(note.support) == {"Token Drum", "Goblin Lord"}


pytestmark = pytest.mark.anyio


@pytest.fixture
def messages() -> FakeMessages:
    return FakeMessages()


@pytest.fixture
async def database(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    reset_card_index()
    reset_rate_limit()
    async with sessionmaker() as session:
        for values in tip_specs():
            values = {k: v for k, v in values.items() if k != "scryfall_oracle_id"}
            foreign = {"German": "Goblinmacher"} if values["name"] == "Boss Maker" else {}
            session.add(Card(layout="normal", foreign_names=foreign, **values))
        await session.commit()
    yield sessionmaker
    reset_card_index()
    reset_rate_limit()


@pytest.fixture
def client(
    database: async_sessionmaker[AsyncSession], messages: FakeMessages
) -> Iterator[TestClient]:
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with database() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_assistant] = lambda: fake_assistant(messages)
    with TestClient(app) as test_client:
        yield test_client


async def test_find_commanders(client: TestClient) -> None:
    def names(**params: str) -> list[str]:
        response = client.get("/api/commanders", params=params)
        assert response.status_code == 200, response.text
        return [c["name"] for c in response.json()]

    assert names()[:2] == ["Plain Goblin Legend", "Boss Maker"]  # most played first
    assert names(q="boss mkaer")[0] == "Boss Maker"
    assert names(q="goblinmach")[0] == "Boss Maker"  # the German name
    assert names(q="izzet") == ["Izzet Boss"]
    assert "Goblin Lord" not in names(q="Goblin Lord")  # not legendary
    assert names(q="100%") == []
    assert names(colors="UR") == ["Izzet Boss"]
    collection = client.post("/api/collections", json={"name": "C", "text": "1 Izzet Boss"}).json()
    assert names(collection=collection["id"]) == ["Izzet Boss"]


def test_search_commanders_by_properties() -> None:
    cards = [
        indexed(s)
        for s in (
            legend("Goblin King", "Other Goblins you control get +1/+1.", "R", 3,
                   power="2", toughness="2", edhrec_rank=900),
            legend("Goblin Maker", "{T}: Create a 1/1 red Goblin creature token for each Goblin"
                   " you control.", "R", 4, power="3", toughness="3", edhrec_rank=100),
            legend("Goblin Runt", "Haste", "R", 1, power="1", toughness="1", edhrec_rank=1),
            legend("Sky Mage", "Flying\nWhenever you draw a card, each opponent loses 1 life.",
                   "U", 5, color_identity=["U", "B"], keywords=["Flying"], power="*",
                   toughness="4", subtypes=["Wizard"], edhrec_rank=5),
            legend("Stone Golem", "Stone Golem can't be blocked.", "", 7, power="7", toughness="7",
                   type_line="Legendary Artifact Creature — Golem", subtypes=["Golem"]),
            spec("Common Goblin", "Haste", "R", 1, subtypes=["Goblin"], legalities=LEGAL),
        )
    ]  # fmt: skip

    def names(**fields: Any) -> list[str]:
        return [f.card.name for f in search_commanders(cards, CommanderFilter(**fields), THEMES)]

    goblin = Tag("type", "Goblin")
    assert names()[0] == "Goblin Runt"  # most played first
    # Rewarding the type beats only being one, however much it is played.
    assert names(tags=(goblin,)) == ["Goblin Maker", "Goblin King", "Goblin Runt"]
    maker = search_commanders(cards, CommanderFilter(tags=(goblin,)), THEMES)[0]
    assert maker.matches[0].roles == ("member", "enabler", "payoff")
    assert names(tags=(goblin, Tag("theme", "tokens"))) == ["Goblin Maker"]  # every tag
    assert names(tags=(Tag("keyword", "Flying"),)) == ["Sky Mage"]

    assert names(colors=frozenset("UB")) == ["Sky Mage"]
    assert names(colors=frozenset("U")) == []
    assert names(colors=frozenset("U"), color_match="including") == ["Sky Mage"]
    assert "Sky Mage" not in names(colors=frozenset("UR"), color_match="within")
    assert names(colors=frozenset()) == ["Stone Golem"]

    assert names(text="draws") == []
    assert names(text="opponent draw") == ["Sky Mage"]  # any order
    assert names(text='"opponent draw"') == []
    assert names(text='"draw a card" LOSES') == ["Sky Mage"]
    assert names(text="cardname") == []
    assert names(text="+1/+1") == ["Goblin King"]

    assert names(card_type="Artifact") == ["Stone Golem"]
    assert names(mana_value=Range(3, 4)) == ["Goblin Maker", "Goblin King"]
    assert names(power=Range(high=2)) == ["Goblin Runt", "Goblin King"]  # "*" is no number
    assert names(toughness=Range(low=4)) == ["Sky Mage", "Stone Golem"]


async def test_find_commanders_by_properties(client: TestClient) -> None:
    def names(**params: Any) -> list[str]:
        response = client.get("/api/commanders", params=params)
        assert response.status_code == 200, response.text
        return [c["name"] for c in response.json()]

    assert names(tag=["type:Goblin", "theme:tokens"]) == ["Boss Maker"]
    assert names(tag="type:Goblin", q="legend") == ["Plain Goblin Legend"]
    assert names(text="number of goblins", mana_value_min=4, mana_value_max=4) == ["Boss Maker"]
    assert names(colors="U", color_match="including") == ["Izzet Boss"]
    assert names(colors="C") == []
    found = client.get("/api/commanders", params={"tag": "type:Goblin"}).json()[0]
    assert found["mana_value"] == 4
    assert found["matches"][0]["kind"] == "type" and "payoff" in found["matches"][0]["roles"]
    for bad in ({"tag": "theme:nope"}, {"tag": "Goblin"}, {"colors": "X"}, {"card_type": "Land"}):
        assert client.get("/api/commanders", params=bad).status_code == 422


async def test_tips_api_and_building_without_tags(client: TestClient) -> None:
    response = client.post("/api/commanders/tips", json={"commanders": ["Boss Maker"]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["colors"] == ["R"]
    assert {"kind": "theme", "value": "tokens"}.items() <= body["tags"][0].items() or any(
        t["value"] == "tokens" for t in body["tags"]
    )
    assert {g["id"] for g in body["groups"]} >= {"synergy", "ramp", "removal", "protection"}
    unknown = client.post("/api/commanders/tips", json={"commanders": ["Nobody"]})
    assert unknown.status_code == 422

    built = client.post(
        "/api/builder/decks",
        json={
            "format": "commander",
            "commander": "Boss Maker",
            "include": ["Fast Boots"],
            "archetypes": ["midrange"],
        },
    )
    assert built.status_code == 200, built.text
    result = built.json()
    assert {t["value"] for t in result["tags"]} == {t["value"] for t in body["tags"]}
    (variant,) = result["variants"]
    assert variant["validation"]["legal"]
    assert "Fast Boots" in {c["name"] for c in variant["cards"]}
    (note,) = variant["overview"]["commanders"]
    assert note["name"] == "Boss Maker" and note["support"]

    assert client.post("/api/builder/decks", json={"format": "commander"}).status_code == 422
    modern = {"format": "modern", "commander": "Boss Maker"}
    assert client.post("/api/builder/decks", json=modern).status_code == 422


async def test_claude_ranks_and_the_server_checks_the_names(
    client: TestClient, messages: FakeMessages
) -> None:
    picks = [
        ("Token Drum", " Pumps every token. "),
        ("token drum", "again"),
        ("bear 3", "Not among the candidates, but real."),
        ("Made Up Card", "does not exist"),
        ("Cancel 0", "wrong color"),
        ("Banned Goblin", "not legal"),
        ("Mind Rock", "already in the deck"),
        ("Boss Maker", "is the commander"),
        ("Mountain", "basic land"),
    ]
    messages.response = reply(
        CommanderAdvice(
            strategy=" Go wide. ", picks=[CommanderPick(name=n, reason=r) for n, r in picks]
        )
    )
    request = {
        "commanders": ["Boss Maker"],
        "cards": [{"name": "Mind Rock", "quantity": 1}],
        "language": "de",
    }
    response = client.post("/api/assistant/commander-tips", json=request)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["strategy"] == "Go wide."
    assert [p["name"] for p in body["picks"]] == ["Token Drum", "Bear 3"]
    assert body["picks"][0]["explanation"] == "Pumps every token."
    assert body["picks"][0]["reasons"]

    call = messages.calls[0]
    assert "German" in call["system"]
    context = call["messages"][0]["content"]
    assert '"name":"Boss Maker"' in context and "Create X 1/1 red Goblin" in context
    assert '"color_identity":["R"]' in context
    assert '"deck":[{"name":"Mind Rock","quantity":1' in context
    assert '"group":"synergy:theme:tokens"' in context

    # Only owned cards: a real card outside the collection is dropped.
    collection = client.post(
        "/api/collections", json={"name": "C", "text": "1 Token Drum\n1 Goblin 3"}
    ).json()
    owned = client.post(
        "/api/assistant/commander-tips", json={**request, "collection": collection["id"]}
    ).json()
    assert [p["name"] for p in owned["picks"]] == ["Token Drum"]

    messages.response = reply(None, "schema_enforcement_failed")
    failed = client.post("/api/assistant/commander-tips", json=request)
    assert failed.status_code == 502


async def test_game_plan_gets_the_commanders_text(
    client: TestClient, messages: FakeMessages
) -> None:
    built = client.post(
        "/api/builder/decks", json={"format": "commander", "commander": "Boss Maker"}
    ).json()
    messages.response = reply(PlanText(paragraphs=["Go."]))
    response = client.post(
        "/api/assistant/game-plan", json={"overview": built["variants"][0]["overview"]}
    )
    assert response.status_code == 200, response.text
    assert "Create X 1/1 red Goblin" in messages.calls[0]["messages"][0]["content"]


async def test_mcp_commander_tools(database: async_sessionmaker[AsyncSession]) -> None:
    server: Any = create_mcp_server(lambda: database)

    async def call(name: str, **arguments: Any) -> Any:
        result = await server.call_tool(name, arguments)
        assert not result.is_error, result.content
        return result.structured_content

    found = await call("find_commanders", query="boss maker")
    assert found["result"][0]["name"] == "Boss Maker"
    found = await call(
        "find_commanders", tags=[{"kind": "type", "value": "Goblin"}], text="number of", colors="R"
    )
    assert [c["name"] for c in found["result"]] == ["Boss Maker"]
    tips = await call("commander_tips", commander="boss maker", decklist="1 Mind Rock")
    names = {c["name"] for g in tips["groups"] for c in g["cards"]}
    assert "Token Drum" in names and "Mind Rock" not in names
    built = await call(
        "build_deck", format="commander", commander="Boss Maker", include=["Fast Boots"]
    )
    assert "Fast Boots" in built["decklist"]
    assert built["overview"]["commanders"][0]["name"] == "Boss Maker"
