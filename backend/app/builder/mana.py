"""Check a deck's mana: land count, color sources and curve.

The numbers follow the usual rules of thumb for 60-card decks (about 40 % lands,
color source counts after Frank Karsten's mana base articles) and are scaled for
40-card limited decks and 100-card commander decks. They are guidelines, not rules.
"""

import math
import re
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel

from app.builder.build import is_land
from app.themes.matching import IndexedCard

COLORS = "WUBRG"
BASIC_TYPES = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}
ADD_MANA = re.compile(r"\badd\b[^.]*", re.IGNORECASE)
SYMBOL = re.compile(r"\{([WUBRG])\}")
ANY_COLOR = re.compile(r"mana of any (?:one )?(?:color|type)|any color", re.IGNORECASE)
SEARCH = re.compile(r"search your library for [^.]*", re.IGNORECASE)
COST_SYMBOL = re.compile(r"\{([^}]+)\}")

# Color sources a 60-card deck needs to cast a spell on curve, by colored pips of
# that color (1-3) and mana value (1-4+).
SOURCES_60 = {
    1: (14, 13, 12, 10),
    2: (21, 21, 18, 16),
    3: (23, 23, 23, 20),
}

IssueCode = Literal[
    "too_few_lands",
    "too_many_lands",
    "too_few_sources",
    "few_early_plays",
    "high_curve",
]


class ManaIssue(BaseModel):
    code: IssueCode
    # Color for source issues.
    color: str | None = None
    have: float
    need: float
    # Source issues: a color with spare sources whose basics could be swapped.
    swap_from: str | None = None


class ManaCheck(BaseModel):
    deck_size: int
    lands: int
    recommended_lands: int
    sources: dict[str, int]
    required_sources: dict[str, int]
    early_plays: int
    issues: list[ManaIssue]


def land_colors(card: IndexedCard) -> list[str]:
    """Colors of mana a land can make (or fetch), in WUBRG order."""
    if not is_land(card):
        return []
    # Basic land types make their color (from the subtypes, or the type line's subtypes).
    land_types = set(card.subtypes) | set(card.type_line.partition("—")[2].split())
    found = {color for name, color in BASIC_TYPES.items() if name in land_types}
    text = card.text
    for clause in ADD_MANA.findall(text):
        found.update(SYMBOL.findall(clause))
        if ANY_COLOR.search(clause):
            found.update(COLORS)
    for clause in SEARCH.findall(text):
        found.update(color for name, color in BASIC_TYPES.items() if name in clause)
        if re.search(r"basic land card", clause, re.IGNORECASE) and not found:
            # Fetches any basic land, e.g. Evolving Wilds: counts as every color.
            found.update(COLORS)
    return [c for c in COLORS if c in found]


def color_pips(mana_cost: str | None) -> dict[str, int]:
    """Plain colored pips per color; hybrid and Phyrexian symbols are not counted."""
    pips: dict[str, int] = {}
    for symbol in COST_SYMBOL.findall(mana_cost or ""):
        if symbol in COLORS:
            pips[symbol] = pips.get(symbol, 0) + 1
    return pips


def _scale(size: int) -> float:
    if size <= 60:
        return size / 60
    # Commander decks draw more cards per game, so they need fewer sources per card.
    return 1 + (size - 60) / 120


def recommended_lands(size: int, average_mv: float, ramp: int) -> int:
    share = 0.40 + 0.04 * (average_mv - 3)
    if size <= 40:
        share += 0.025
    elif size >= 99:
        share -= 0.03
    share = min(max(share, 0.33), 0.46)
    return max(round(size * share) - ramp // 4, 0)


def mana_check(cards: Sequence[tuple[IndexedCard, int]], ramp: int = 0) -> ManaCheck | None:
    """Check the main deck (and commander) given as (card, quantity) pairs."""
    lands = 0
    spells = 0
    early = 0
    total_mv = 0.0
    sources = dict.fromkeys(COLORS, 0)
    required = dict.fromkeys(COLORS, 0)
    for card, quantity in cards:
        if is_land(card):
            lands += quantity
            for color in land_colors(card):
                sources[color] += quantity
            continue
        spells += quantity
        total_mv += card.mana_value * quantity
        early += quantity if card.mana_value <= 2 else 0
        for color, count in color_pips(card.mana_cost).items():
            row = SOURCES_60[min(count, 3)]
            need = row[min(max(math.ceil(card.mana_value), 1), 4) - 1]
            required[color] = max(required[color], need)
    size = lands + spells
    if size < 20:
        return None
    scale = _scale(size)
    needed = {c: min(round(n * scale), lands) for c, n in required.items() if n > 0 and lands > 0}
    average = total_mv / spells if spells else 0.0
    recommended = recommended_lands(size, average, ramp)
    issues: list[ManaIssue] = []
    if lands < recommended - 1:
        issues.append(ManaIssue(code="too_few_lands", have=lands, need=recommended))
    elif lands > recommended + 2:
        issues.append(ManaIssue(code="too_many_lands", have=lands, need=recommended))
    spare = {c: sources[c] - needed.get(c, 0) for c in COLORS if sources[c] > 0}
    for color, need in sorted(needed.items(), key=lambda item: COLORS.index(item[0])):
        missing = need - sources[color]
        if missing <= 0:
            continue
        donors = [c for c, extra in spare.items() if c != color and extra >= missing]
        issues.append(
            ManaIssue(
                code="too_few_sources",
                color=color,
                have=sources[color],
                need=need,
                swap_from=max(donors, key=lambda c: spare[c]) if donors else None,
            )
        )
    if spells >= 10 and early < 0.2 * spells:
        issues.append(ManaIssue(code="few_early_plays", have=early, need=math.ceil(0.2 * spells)))
    limit = 4.0 if size >= 99 else 3.5
    if spells >= 10 and average > limit:
        issues.append(ManaIssue(code="high_curve", have=round(average, 2), need=limit))
    return ManaCheck(
        deck_size=size,
        lands=lands,
        recommended_lands=recommended,
        sources={c: n for c, n in sources.items() if n > 0 or c in needed},
        required_sources=needed,
        early_plays=early,
        issues=issues,
    )
