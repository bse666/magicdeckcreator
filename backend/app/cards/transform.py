"""Convert MTGJSON AtomicCards entries into rows for the cards table.

MTGJSON lists one entry per face for multi-face cards (split, transform, MDFC,
adventure, ...). They are merged into a single row; the per-face details are
kept in ``faces``.
"""

from typing import Any

FACE_FIELDS = (
    "faceName",
    "manaCost",
    "type",
    "text",
    "power",
    "toughness",
    "loyalty",
    "defense",
    "colors",
    "side",
)


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _face(entry: dict[str, Any]) -> dict[str, Any]:
    return {key: entry[key] for key in FACE_FIELDS if key in entry}


def card_row(name: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Build one cards-table row from all MTGJSON entries of a card name."""
    if not entries:
        raise ValueError(f"No entries for card {name!r}")
    entries = sorted(entries, key=lambda e: str(e.get("side", "a")))
    front = entries[0]
    multi = len(entries) > 1

    def joined(key: str, sep: str) -> str:
        return sep.join(str(e[key]) for e in entries if e.get(key))

    foreign: dict[str, str] = {}
    for item in front.get("foreignData", []):
        language, foreign_name = item.get("language"), item.get("name")
        if language and foreign_name:
            foreign.setdefault(language, foreign_name)

    return {
        "name": name,
        "ascii_name": front.get("asciiName"),
        "layout": front.get("layout", "normal"),
        "mana_cost": joined("manaCost", " // ") or None,
        "mana_value": float(front.get("manaValue", 0) or 0),
        "colors": _unique([c for e in entries for c in e.get("colors", [])]),
        "color_identity": list(front.get("colorIdentity", [])),
        "type_line": joined("type", " // ") if multi else front.get("type", ""),
        "supertypes": _unique([t for e in entries for t in e.get("supertypes", [])]),
        "types": _unique([t for e in entries for t in e.get("types", [])]),
        "subtypes": _unique([t for e in entries for t in e.get("subtypes", [])]),
        "keywords": _unique([k for e in entries for k in e.get("keywords", [])]),
        "oracle_text": joined("text", "\n//\n"),
        "power": front.get("power"),
        "toughness": front.get("toughness"),
        "loyalty": front.get("loyalty"),
        "defense": front.get("defense"),
        "legalities": dict(front.get("legalities", {})),
        "printings": list(front.get("printings", [])),
        "foreign_names": foreign,
        "faces": [_face(e) for e in entries] if multi else [],
        "scryfall_oracle_id": front.get("identifiers", {}).get("scryfallOracleId"),
        "edhrec_rank": front.get("edhrecRank"),
        "is_funny": bool(front.get("isFunny", False)),
        "is_reserved": bool(front.get("isReserved", False)),
    }
