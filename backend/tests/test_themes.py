from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.models import Card
from app.db import get_session
from app.main import create_app
from app.themes.catalog import load_themes
from app.themes.index import reset_card_index
from app.themes.matching import IndexedCard, Tag, normalize_text, plural, rank_cards
from app.themes.suggest import similarity

THEMES = {t.id: t for t in load_themes().themes}


def card(name: str, text: str, **fields: Any) -> IndexedCard:
    values: dict[str, Any] = {
        "mana_cost": "{1}{R}",
        "mana_value": 2.0,
        "type_line": "Creature",
        "color_identity": ["R"],
        "types": ["Creature"],
        "subtypes": [],
        "keywords": [],
        "legalities": {"modern": "Legal"},
        "edhrec_rank": None,
        "scryfall_oracle_id": None,
    }
    values.update(fields)
    return IndexedCard.build(name=name, oracle_text=text, **values)


GOBLIN = card("Goblin Guide", "Haste\nWhenever Goblin Guide attacks, ...", subtypes=["Goblin"])
LORD = card("Goblin King", "Other Goblins get +1/+1 and have mountainwalk.", subtypes=["Goblin"])
MAKER = card("Krenko's Command", "Create two 1/1 red Goblin creature tokens.", types=["Sorcery"])
CHANGELING = card(
    "Shapeshifter", "Changeling (This card is every creature type.)", keywords=["Changeling"]
)
BOLT = card("Lightning Bolt", "Lightning Bolt deals 3 damage to any target.", types=["Instant"])
SOUL = card(
    "Soul Warden",
    "Whenever another creature enters, you gain 1 life.",
    color_identity=["W"],
)
AJANI = card(
    "Ajani's Pridemate", "Whenever you gain life, put a +1/+1 counter on Ajani's Pridemate."
)


def test_normalize_removes_reminder_text_and_own_name() -> None:
    text = normalize_text(
        "Flying (This creature can't be blocked.)\nGoblin Guide attacks.", ["Goblin Guide"]
    )
    assert text == "Flying \nCARDNAME attacks."


def test_plural_forms() -> None:
    assert plural("Goblin") == "Goblins"
    assert plural("Elf") == "Elves"
    assert plural("Fox") == "Foxes"
    assert plural("Faerie") == "Faeries"
    assert plural("Fairy") == "Fairies"


def test_creature_type_roles() -> None:
    ranked = rank_cards([GOBLIN, LORD, MAKER, CHANGELING, BOLT], [Tag("type", "Goblin")], THEMES)
    roles = {s.card.name: s.matches[0].roles for s in ranked}
    # The card's own name ("Goblin Guide attacks") is not a reference to Goblins.
    assert roles["Goblin Guide"] == ("member",)
    assert roles["Goblin King"] == ("member", "payoff")
    assert roles["Krenko's Command"] == ("enabler",)
    assert roles["Shapeshifter"] == ("member",)
    assert "Lightning Bolt" not in roles
    assert ranked[0].card.name == "Goblin King"


def test_theme_rules_and_multi_tag_bonus() -> None:
    lifegain = rank_cards([SOUL, AJANI, BOLT], [Tag("theme", "lifegain")], THEMES)
    assert [s.card.name for s in lifegain] == ["Ajani's Pridemate", "Soul Warden"]
    assert lifegain[0].matches[0].roles == ("payoff",)
    assert lifegain[1].matches[0].roles == ("enabler",)

    both = rank_cards([AJANI], [Tag("theme", "lifegain"), Tag("theme", "counters")], THEMES)
    single = rank_cards([AJANI], [Tag("theme", "lifegain")], THEMES)
    assert len(both[0].matches) == 2
    assert both[0].score > single[0].score + both[0].matches[1].score


def test_keyword_member_and_payoff() -> None:
    flyer = card("Bird", "Flying", keywords=["Flying"])
    lord = card("Sky Lord", "Other creatures you control with flying get +1/+1.")
    ranked = rank_cards([flyer, lord, BOLT], [Tag("keyword", "Flying")], THEMES)
    assert {s.card.name: s.matches[0].roles for s in ranked} == {
        "Bird": ("member",),
        "Sky Lord": ("payoff",),
    }


def test_similarity_prefers_prefixes_and_tolerates_typos() -> None:
    assert similarity("gob", "Goblin") > similarity("gob", "Hobgoblin")
    assert similarity("goblni", "Goblin") >= 0.6
    assert similarity("zzz", "Goblin") < 0.6


pytestmark = pytest.mark.anyio

DB_CARDS: list[dict[str, Any]] = [
    {
        "name": "Goblin Guide",
        "oracle_text": "Haste\nWhenever Goblin Guide attacks, ...",
        "subtypes": ["Goblin"],
        "keywords": ["Haste"],
        "color_identity": ["R"],
        "legalities": {"modern": "Legal"},
    },
    {
        "name": "Goblin King",
        "oracle_text": "Other Goblins get +1/+1 and have mountainwalk.",
        "subtypes": ["Goblin"],
        "color_identity": ["R"],
        "legalities": {"legacy": "Legal"},
    },
    {
        "name": "Soul Warden",
        "oracle_text": "Whenever another creature enters, you gain 1 life.",
        "subtypes": ["Human", "Cleric"],
        "color_identity": ["W"],
        "legalities": {"modern": "Legal"},
    },
    {
        "name": "Wind Drake",
        "oracle_text": "Flying (This creature can't be blocked except by creatures with "
        "flying or reach.)",
        "subtypes": ["Drake"],
        "keywords": ["Flying"],
        "color_identity": ["U"],
        "legalities": {"modern": "Legal"},
    },
    {
        "name": "Funny Goblin",
        "oracle_text": "Goblins are funny.",
        "subtypes": ["Goblin"],
        "is_funny": True,
        "legalities": {},
    },
]


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[TestClient]:
    reset_card_index()
    async with sessionmaker() as session:
        for values in DB_CARDS:
            session.add(
                Card(
                    layout="normal",
                    type_line="Creature",
                    types=["Creature"],
                    **{"keywords": [], "color_identity": [], **values},
                )
            )
        await session.commit()
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as test_client:
        yield test_client
    reset_card_index()


async def test_list_themes(client: TestClient) -> None:
    themes = client.get("/api/themes").json()
    assert {"tokens", "lifegain", "graveyard"} <= {t["id"] for t in themes}


async def test_suggest_mixes_themes_types_and_keywords(client: TestClient) -> None:
    goblin = client.get("/api/themes/suggest", params={"q": "goblni"}).json()
    assert goblin[0] == {
        "kind": "type",
        "value": "Goblin",
        "label": "Goblin",
        "matched": "Goblin",
        "card_count": 2,
    }
    german = client.get("/api/themes/suggest", params={"q": "lebenspunkte"}).json()
    assert german[0]["kind"] == "theme"
    assert german[0]["value"] == "lifegain"
    haste = client.get("/api/themes/suggest", params={"q": "hast"}).json()
    assert {"kind": "keyword", "value": "Haste"}.items() <= haste[0].items()


async def test_match_filters_by_format_and_colors(client: TestClient) -> None:
    body = {"tags": [{"kind": "type", "value": "Goblin"}]}
    everything = client.post("/api/themes/match", json=body).json()
    assert [c["name"] for c in everything["cards"]] == ["Goblin King", "Goblin Guide"]
    assert everything["cards"][0]["matches"] == [
        {"kind": "type", "value": "Goblin", "roles": ["member", "payoff"], "score": 7}
    ]
    modern = client.post("/api/themes/match", json={**body, "format": "modern"}).json()
    assert [c["name"] for c in modern["cards"]] == ["Goblin Guide"]
    white = client.post("/api/themes/match", json={**body, "colors": ["W"]}).json()
    assert white == {"total": 0, "cards": []}


async def test_tag_info(client: TestClient) -> None:
    goblin = client.get("/api/themes/info", params={"kind": "type", "value": "Goblin"}).json()
    assert goblin == {
        "kind": "type",
        "value": "Goblin",
        "card_count": 2,
        "creature_share": 1.0,
        "colors": ["R"],
        "examples": ["Goblin Guide", "Goblin King"],
        "reminder": None,
    }
    flying = client.get("/api/themes/info", params={"kind": "keyword", "value": "Flying"}).json()
    assert flying["reminder"] == (
        "This creature can't be blocked except by creatures with flying or reach."
    )
    lifegain = client.get("/api/themes/info", params={"kind": "theme", "value": "lifegain"})
    assert lifegain.json()["examples"] == ["Soul Warden"]
    missing = client.get("/api/themes/info", params={"kind": "theme", "value": "nope"})
    assert missing.status_code == 404


async def test_related_excludes_chosen_tags(client: TestClient) -> None:
    body = {"tags": [{"kind": "type", "value": "Goblin"}]}
    related = client.post("/api/themes/related", json=body).json()
    assert all(r["value"] != "Goblin" for r in related)


async def test_match_rejects_unknown_theme_and_format(client: TestClient) -> None:
    response = client.post("/api/themes/match", json={"tags": [{"kind": "theme", "value": "x"}]})
    assert response.status_code == 422
    assert response.json()["detail"] == {"code": "unknown_themes", "themes": ["x"]}
    response = client.post(
        "/api/themes/match",
        json={"tags": [{"kind": "type", "value": "Goblin"}], "format": "nope"},
    )
    assert response.json()["detail"] == {"code": "unknown_format"}


def test_every_theme_has_an_english_name_in_the_frontend() -> None:
    import json
    from pathlib import Path

    locale = Path(__file__).parents[2] / "frontend" / "src" / "locales" / "en.json"
    names = json.loads(locale.read_text(encoding="utf-8"))["themes"]["names"]
    assert set(THEMES) <= set(names)


def test_related_tags_prefer_tags_shared_by_the_pool() -> None:
    from collections import Counter

    from app.themes.catalog import load_themes
    from app.themes.index import CardIndex
    from app.themes.matching import IndexedCard, Tag
    from app.themes.related import related_tags

    def card(name: str, subtypes: list[str], keywords: list[str]) -> IndexedCard:
        return IndexedCard.build(
            name=name,
            oracle_text="",
            mana_cost=None,
            mana_value=2,
            type_line="Creature",
            color_identity=["G"],
            types=["Creature"],
            subtypes=subtypes,
            keywords=keywords,
            legalities={},
            edhrec_rank=None,
            scryfall_oracle_id=None,
        )

    elves = [card(f"Elf {i}", ["Elf", "Druid"], ["Reach"] if i % 2 else []) for i in range(6)]
    others = [card(f"Bear {i}", ["Bear"], ["Reach"]) for i in range(30)]
    cards = tuple(elves + others)
    index = CardIndex(
        key=(1, len(cards)),
        cards=cards,
        subtype_counts=Counter(s for c in cards for s in c.subtypes),
        keyword_counts=Counter(k for c in cards for k in c.keywords),
        by_name={c.name: c for c in cards},
        keyword_reminders={},
    )
    themes = {t.id: t for t in load_themes().themes}
    found = related_tags(index, elves, [Tag("type", "Elf")], themes, 5)
    assert [(r.kind, r.value, r.shared) for r in found] == [("type", "Druid", 6)]
