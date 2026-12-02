"""Open booster packs from MTGJSON booster definitions.

A definition lists booster variants with weights; each variant takes a number
of cards from named sheets, and each sheet weights its cards (MTGJSON set
files, key ``booster``). Sets without a definition get a simple
10 common / 3 uncommon / 1 rare-or-mythic pack.
"""

import random
from typing import Any

FALLBACK_CONTENTS = {"common": 10, "uncommon": 3, "rare": 1}
MYTHIC_CHANCE = 1 / 8


def _weighted_sample(
    weights: dict[str, int], count: int, rng: random.Random, duplicates: bool
) -> list[str]:
    keys = list(weights)
    values = [max(int(weights[k]), 0) for k in keys]
    picked: list[str] = []
    for _ in range(count):
        if not keys or sum(values) == 0:
            break
        (choice,) = rng.choices(range(len(keys)), weights=values)
        picked.append(keys[choice])
        if not duplicates:
            keys.pop(choice)
            values.pop(choice)
    return picked


def open_pack(booster: dict[str, Any], rng: random.Random) -> list[str]:
    """Card uuids of one pack from a booster definition."""
    variants = booster.get("boosters") or []
    if not variants:
        return []
    weights = [max(int(v.get("weight", 1)), 0) for v in variants]
    (variant,) = rng.choices(variants, weights=weights)
    sheets: dict[str, Any] = booster.get("sheets", {})
    uuids: list[str] = []
    for sheet_name, count in variant.get("contents", {}).items():
        sheet = sheets.get(sheet_name)
        if not sheet:
            continue
        uuids += _weighted_sample(
            sheet.get("cards", {}), int(count), rng, bool(sheet.get("allowDuplicates"))
        )
    return uuids


def fallback_pack(cards: dict[str, dict[str, Any]], rng: random.Random) -> list[str]:
    """A pack by rarity for sets without a booster definition."""
    by_rarity: dict[str, list[str]] = {}
    for uuid, card in cards.items():
        by_rarity.setdefault(str(card.get("rarity")), []).append(uuid)
    pack: list[str] = []
    for rarity, count in FALLBACK_CONTENTS.items():
        pool = by_rarity.get(rarity, [])
        if rarity == "rare" and by_rarity.get("mythic") and rng.random() < MYTHIC_CHANCE:
            pool = by_rarity["mythic"]
        pack += rng.sample(pool, min(count, len(pool)))
    return pack


def pack_names(
    booster: dict[str, Any] | None, cards: dict[str, dict[str, Any]], rng: random.Random
) -> list[str]:
    """Card names of one opened pack; unknown uuids are skipped."""
    uuids = open_pack(booster, rng) if booster else []
    if not uuids:
        uuids = fallback_pack(cards, rng)
    return [str(cards[u]["name"]) for u in uuids if u in cards]
