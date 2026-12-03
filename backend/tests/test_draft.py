import random
from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.models import Card
from app.config import Settings
from app.db import get_session
from app.draft import engine
from app.draft.booster import fallback_pack, open_pack, pack_names
from app.draft.models import DraftSet
from app.draft.sets import import_set_list, set_data
from app.main import create_app
from app.themes.index import reset_card_index
from tests.test_builder import pool_specs

BOOSTER = {
    "boosters": [{"contents": {"common": 3, "rareMythic": 1}, "weight": 1}],
    "boostersTotalWeight": 1,
    "sheets": {
        "common": {"cards": {f"c{i}": 1 for i in range(10)}, "totalWeight": 10},
        "rareMythic": {"cards": {"r0": 2, "m0": 1}, "totalWeight": 3},
    },
}
NAMES = {f"c{i}": f"Goblin {i}" for i in range(10)} | {"r0": "Goblin Lord", "m0": "Dragon 0"}
SET_CARDS = {
    uuid: {"name": name, "rarity": "rare" if uuid == "r0" else "mythic" if uuid == "m0" else
           "common"}
    for uuid, name in NAMES.items()
}  # fmt: skip


def test_open_pack_follows_sheets() -> None:
    rng = random.Random(3)
    for _ in range(20):
        pack = open_pack(BOOSTER, rng)
        assert len(pack) == 4 and len(set(pack[:3])) == 3
        assert pack[3] in ("r0", "m0")
    names = pack_names(BOOSTER, SET_CARDS, rng)
    assert len(names) == 4 and names[3] in ("Goblin Lord", "Dragon 0")


def test_fallback_pack_by_rarity() -> None:
    pack = fallback_pack(SET_CARDS, random.Random(1))
    assert len(pack) == 11  # all 10 commons, no uncommons, one rare or mythic
    assert pack_names(None, SET_CARDS, random.Random(1))


def test_set_data_prefers_draft_boosters() -> None:
    booster, cards = set_data(
        {
            "booster": {"play": {"boosters": [1]}, "draft": {"boosters": [2]}},
            "cards": [{"uuid": "a", "name": "A", "rarity": "rare"}, {"uuid": "b"}],
        }
    )
    assert booster == {"boosters": [2]}
    assert cards == {"a": {"name": "A", "rarity": "rare"}}


def lookup(name: str) -> engine.CardInfo:
    return engine.CardInfo(colors=("R",) if "Goblin" in name else ("U",), rarity="common")


def test_engine_passes_packs_and_finishes() -> None:
    seats: list[dict[str, Any]] = [
        {"name": "Ann", "player_id": "a", "bot": False},
        {"name": "Bot 1", "player_id": None, "bot": True},
        {"name": "Bot 2", "player_id": None, "bot": True},
    ]
    rounds = [[[f"r{r}s{s}c{c}" for c in range(3)] for s in range(3)] for r in range(2)]
    state = engine.new_state(seats, rounds)
    engine.run_bots(state, lookup)
    # Bots pick whatever reaches them: seat 2 also picks from seat 1's pack,
    # then both packs wait at seat 0 behind its own.
    assert [len(s["pool"]) for s in state["seats"]] == [0, 1, 2]
    assert [len(q) for q in state["queues"]] == [3, 0, 0]
    with pytest.raises(engine.DraftError):
        engine.pick(state, 0, 999, "r0s0c0")
    while not engine.finished(state):
        pack = engine.current_pack(state, 0)
        assert pack is not None
        engine.pick(state, 0, pack["id"], pack["cards"][0])
        engine.run_bots(state, lookup)
    assert [len(s["pool"]) for s in state["seats"]] == [6, 6, 6]
    picked = sorted(n for s in state["seats"] for n in s["pool"])
    assert picked == sorted(n for r in rounds for s in r for n in s)


def test_bots_stay_in_their_colors() -> None:
    pool = ["Goblin 1", "Goblin 2", "Goblin 3"]
    assert engine.bot_choice(["Island Thing", "Goblin 4"], pool, lookup) == "Goblin 4"


pytestmark = pytest.mark.anyio


async def test_import_set_list(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    sets = {
        "data": [
            {"code": "AAA", "name": "Old", "type": "expansion", "releaseDate": "2020-01-01"},
            {"code": "BBB", "name": "Future", "type": "expansion", "releaseDate": "2030-01-01"},
            {"code": "CCC", "name": "Promo", "type": "promo", "releaseDate": "2020-01-01"},
            {"code": "DDD", "name": "Online", "type": "core", "releaseDate": "2020-01-01",
             "isOnlineOnly": True},
        ]
    }  # fmt: skip
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=sets))
    settings = Settings(mtgjson_base_url="https://mtgjson.example/api/v5")
    count = await import_set_list(
        sessionmaker, settings, today=date(2026, 12, 2), transport=transport
    )
    assert count == 1


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    reset_card_index()
    async with sessionmaker() as session:
        for values in pool_specs():
            values = {k: v for k, v in values.items() if k != "scryfall_oracle_id"}
            session.add(Card(layout="normal", **values))
        session.add(
            DraftSet(
                code="TST", name="Test Set", set_type="expansion", release_date=date(2026, 1, 1),
                booster=BOOSTER, cards=SET_CARDS,
            )
        )  # fmt: skip
        await session.commit()
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client
    reset_card_index()


def draft_round_trip(host: TestClient, guest: TestClient) -> dict[str, Any]:
    game = host.post("/api/games", json={"name": "Friday", "display_name": "Ann"}).json()
    guest.post(f"/api/games/{game['code']}/players", json={"display_name": "Bo"})
    assert host.get("/api/drafts/sets").json()[0]["code"] == "TST"
    created = host.post(f"/api/games/{game['code']}/drafts", json={"set_code": "tst", "seats": 3})
    assert created.status_code == 201
    draft = created.json()
    assert draft["status"] == "lobby" and draft["is_host"]
    url = f"/api/drafts/{draft['id']}"
    assert guest.post(f"{url}/start").json()["detail"] == {"code": "not_host"}
    joined = guest.post(f"{url}/seats").json()
    assert [s["name"] for s in joined["seats"]] == ["Ann", "Bo"]
    listed = host.get(f"/api/games/{game['code']}/drafts").json()
    assert listed[0]["seated"] == 2
    started: dict[str, Any] = host.post(f"{url}/start").json()
    assert started["status"] == "drafting"
    assert sorted(s["name"] for s in started["seats"]) == ["Ann", "Bo", "Bot 1"]
    return started


async def test_draft_with_two_players_and_a_bot(client: TestClient) -> None:
    guest = TestClient(client.app)
    draft = draft_round_trip(client, guest)
    url = f"/api/drafts/{draft['id']}"
    with client.websocket_connect(f"{url}/live") as socket:
        assert socket.receive_json() == {"version": draft["version"]}
        for _ in range(200):
            states = [c.get(url).json() for c in (client, guest)]
            if all(s["status"] == "done" for s in states):
                break
            for player, state in zip((client, guest), states, strict=True):
                if state["pack"]:
                    pack = state["pack"]
                    picked = player.post(
                        f"{url}/picks",
                        json={"pack_id": pack["id"], "card": pack["cards"][0]["name"]},
                    )
                    assert picked.status_code == 200, picked.text
        assert socket.receive_json()["version"] > draft["version"]
    final = client.get(url).json()
    assert final["status"] == "done"
    assert final["total_picks"] == 12
    assert len(final["pool"]) == 12 and all(s["picks"] == 12 for s in final["seats"])
    assert {c["rarity"] for c in final["pool"]} <= {"common", "rare", "mythic"}
    assert all(
        isinstance(c["keywords"], list) and isinstance(c["roles"], list) for c in final["pool"]
    )
    again = client.post(f"{url}/picks", json={"pack_id": 1, "card": "x"})
    assert again.json()["detail"] == {"code": "not_drafting"}


async def test_draft_access(client: TestClient) -> None:
    stranger = TestClient(client.app)
    draft = draft_round_trip(client, TestClient(client.app))
    assert stranger.get(f"/api/drafts/{draft['id']}").json()["detail"] == {"code": "not_in_game"}
    late = client.post(f"/api/drafts/{draft['id']}/seats")
    assert late.json()["detail"] == {"code": "draft_started"}


def test_limited_format_ignores_copy_limits_and_legality() -> None:
    from app.decks.decklist import Entry
    from app.decks.validation import validate
    from app.formats.rules import get_rules

    rules = get_rules("limited")
    assert rules is not None and rules.limited
    card = Card(name="Shock", layout="normal", oracle_text="", legalities={})
    entries = [Entry(name="Shock", quantity=6, board="main")]
    result = validate(entries, {"Shock": card}, rules)
    assert [i.code for i in result.issues] == ["main_too_small"]
    entries.append(Entry(name="Mountain", quantity=34, board="main"))
    mountain = Card(name="Mountain", layout="normal", oracle_text="", legalities={})
    assert validate(entries, {"Shock": card, "Mountain": mountain}, rules).legal


def test_draft_card_hints() -> None:
    from collections import Counter

    from app.draft.api import _card
    from app.themes.index import CardIndex
    from app.themes.matching import IndexedCard

    bolt = IndexedCard.build(
        name="Spark Bolt",
        oracle_text="Flying, haste\nWhen Spark Bolt enters, it deals 2 damage to any target.",
        mana_cost="{1}{R}",
        mana_value=2,
        type_line="Creature — Elemental",
        color_identity=["R"],
        types=["Creature"],
        subtypes=["Elemental"],
        keywords=["Flying", "Haste", "Ward", "Menace"],
        legalities={},
        edhrec_rank=None,
        scryfall_oracle_id=None,
    )
    index = CardIndex(
        key=(1, 1),
        cards=(bolt,),
        subtype_counts=Counter(),
        keyword_counts=Counter(),
        by_name={bolt.name: bolt},
        keyword_reminders={},
    )
    card = _card("Spark Bolt", index, {"Spark Bolt": "uncommon"})
    assert card.keywords == ["Flying", "Haste", "Ward"]
    assert card.roles == ["removal"]
    assert _card("Unknown", index, {}).keywords == []
