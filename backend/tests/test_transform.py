import json
from pathlib import Path

from app.cards.transform import card_row

DATA = json.loads((Path(__file__).parent / "fixtures" / "AtomicCards.sample.json").read_text())[
    "data"
]


def test_single_face_card() -> None:
    row = card_row("Lightning Bolt", DATA["Lightning Bolt"])
    assert row["mana_cost"] == "{R}"
    assert row["mana_value"] == 1.0
    assert row["type_line"] == "Instant"
    assert row["foreign_names"] == {"German": "Blitzschlag"}
    assert row["legalities"]["modern"] == "Legal"
    assert row["faces"] == []


def test_transform_card_merges_faces() -> None:
    name = "Delver of Secrets // Insectile Aberration"
    row = card_row(name, list(reversed(DATA[name])))
    assert row["mana_cost"] == "{U}"
    assert row["type_line"] == "Creature — Human Wizard // Creature — Human Insect"
    assert row["subtypes"] == ["Human", "Wizard", "Insect"]
    assert row["keywords"] == ["Flying"]
    assert row["power"] == "1"
    assert [f["faceName"] for f in row["faces"]] == ["Delver of Secrets", "Insectile Aberration"]
    assert "//" in row["oracle_text"]


def test_split_card_joins_mana_costs() -> None:
    row = card_row("Fire // Ice", DATA["Fire // Ice"])
    assert row["mana_cost"] == "{1}{R} // {1}{U}"
    assert row["colors"] == ["R", "U"]
