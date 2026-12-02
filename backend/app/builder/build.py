"""Build 60-card decks from theme matches.

The builder is rule-based and deterministic:

1. Pick colors (given by the user, or the colors the best theme cards share).
2. For each archetype (aggro, midrange, control) fill the non-land slots
   greedily: theme cards first, then role quotas (creatures, removal, card
   draw, ...), then the best remaining cards, all within a mana curve.
3. Add lands: dual lands for multicolor decks, basic lands split by the
   colored mana symbols of the spells.
"""

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.builder.roles import Function, functions
from app.formats.rules import FormatRules
from app.themes.catalog import Theme
from app.themes.matching import CardScore, IndexedCard, Tag, rank_cards

Archetype = Literal["aggro", "midrange", "control"]
ARCHETYPES: tuple[Archetype, ...] = ("aggro", "midrange", "control")
COLORS = ("W", "U", "B", "R", "G")
BASIC_FOR_COLOR = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}
ANY_NUMBER = "A deck can have any number of cards named"
THEME_SHARE = 0.45  # share of spell slots reserved for the best theme cards
POPULARITY_SCALE = 20000
ENTERS_TAPPED = re.compile(r"\benters (?:the battlefield )?tapped\b(?! unless)", re.IGNORECASE)


@dataclass(frozen=True)
class Profile:
    lands: int
    max_mana_value: int
    # Upper share of spell slots per mana value bucket (1 means 0-1).
    curve: dict[int, float]
    quotas: dict[Function, int]
    max_creatures: int
    bonus: dict[Function, float]
    mana_value_penalty: float
    penalty_from: int


PROFILES: dict[Archetype, Profile] = {
    "aggro": Profile(
        lands=21,
        max_mana_value=4,
        curve={1: 0.35, 2: 0.45, 3: 0.3, 4: 0.12, 5: 0.0, 6: 0.0},
        quotas={"creature": 18, "removal": 4},
        max_creatures=39,
        bonus={"creature": 2.0, "removal": 1.0, "threat": -2.0},
        mana_value_penalty=1.0,
        penalty_from=2,
    ),
    "midrange": Profile(
        lands=24,
        max_mana_value=6,
        curve={1: 0.2, 2: 0.33, 3: 0.3, 4: 0.22, 5: 0.12, 6: 0.08},
        quotas={"creature": 14, "removal": 6, "draw": 2},
        max_creatures=26,
        bonus={"creature": 1.0, "removal": 2.0, "draw": 1.0, "threat": 1.0},
        mana_value_penalty=0.4,
        penalty_from=4,
    ),
    "control": Profile(
        lands=26,
        max_mana_value=8,
        curve={1: 0.15, 2: 0.33, 3: 0.3, 4: 0.22, 5: 0.15, 6: 0.12},
        quotas={"removal": 7, "counter": 4, "draw": 4, "sweeper": 2, "threat": 2},
        max_creatures=12,
        bonus={
            "removal": 2.0,
            "counter": 2.0,
            "sweeper": 2.0,
            "draw": 2.0,
            "threat": 1.0,
            "creature": -1.0,
        },
        mana_value_penalty=0.0,
        penalty_from=8,
    ),
}


@dataclass
class Pick:
    card: IndexedCard
    quantity: int
    functions: frozenset[Function]
    theme: CardScore | None


@dataclass
class BuiltDeck:
    archetype: Archetype
    colors: list[str]
    picks: list[Pick] = field(default_factory=list)
    basics: dict[str, int] = field(default_factory=dict)

    @property
    def spell_count(self) -> int:
        return sum(p.quantity for p in self.picks if "Land" not in p.card.types)

    @property
    def card_count(self) -> int:
        return sum(p.quantity for p in self.picks) + sum(self.basics.values())


def is_land(card: IndexedCard) -> bool:
    return "Land" in card.types and len(card.types) == 1


def is_basic(card: IndexedCard) -> bool:
    return card.type_line.startswith(("Basic ", "Basic Snow "))


def playable(card: IndexedCard, format_id: str, colors: Iterable[str]) -> bool:
    return card.legalities.get(format_id) in ("Legal", "Restricted") and set(
        card.color_identity
    ) <= set(colors)


def choose_colors(ranked: Sequence[CardScore], limit: int = 60) -> list[str]:
    """Pick one or two colors that the best theme cards share."""
    weight: dict[str, float] = {}
    for scored in [s for s in ranked if not is_land(s.card)][:limit]:
        identity = scored.card.color_identity
        for color in identity:
            weight[color] = weight.get(color, 0.0) + scored.score / len(identity)
    if not weight:
        return ["R"]
    ordered = sorted(weight, key=lambda c: (-weight[c], COLORS.index(c)))
    first = ordered[0]
    if len(ordered) > 1 and weight[ordered[1]] >= 0.35 * weight[first]:
        return sorted(ordered[:2], key=COLORS.index)
    return [first]


def only_payoff(theme: CardScore) -> bool:
    return all(m.roles == ("payoff",) for m in theme.matches)


def buildable(card: IndexedCard) -> bool:
    """Skip duplicate-face reprints ("X // X") and cards that need colorless mana ({C})."""
    faces = card.name.split(" // ")
    if len(faces) > 1 and len(set(faces)) == 1:
        return False
    return "{C}" not in (card.mana_cost or "")


def bucket(card: IndexedCard) -> int:
    return min(max(math.ceil(card.mana_value), 1), 6)


def max_copies(card: IndexedCard, format_id: str, rules: FormatRules, archetype: Archetype) -> int:
    if card.legalities.get(format_id) == "Restricted":
        return 1
    if ANY_NUMBER in card.text:
        return rules.max_copies
    if card.type_line.startswith("Legendary") or card.mana_value >= 5:
        return min(2, rules.max_copies)
    if archetype == "aggro" and card.mana_value >= 4:
        return min(2, rules.max_copies)
    return rules.max_copies


def popularity(card: IndexedCard) -> float:
    if card.edhrec_rank is None:
        return 0.0
    return 2.0 * (1 - min(card.edhrec_rank, POPULARITY_SCALE) / POPULARITY_SCALE)


class _Filler:
    def __init__(
        self,
        archetype: Archetype,
        rules: FormatRules,
        format_id: str,
        candidates: list[tuple[IndexedCard, frozenset[Function], CardScore | None]],
        top_score: float,
    ) -> None:
        self.archetype = archetype
        self.profile = PROFILES[archetype]
        self.rules = rules
        self.format_id = format_id
        self.slots = rules.min_main_deck - self.profile.lands
        self.picks: dict[str, Pick] = {}
        self.top_score = top_score or 1.0
        self.candidates = sorted(
            candidates, key=lambda c: (-self.value(c[0], c[1], c[2]), c[0].name)
        )

    def value(
        self, card: IndexedCard, roles: frozenset[Function], theme: CardScore | None
    ) -> float:
        profile = self.profile
        value = 8.0 * (theme.score / self.top_score) if theme else 0.0
        value += sum(profile.bonus.get(role, 0.0) for role in roles)
        value += popularity(card)
        excess = card.mana_value - profile.penalty_from
        if excess > 0:
            value -= profile.mana_value_penalty * excess
        return value

    def payoffs(self) -> int:
        return sum(p.quantity for p in self.picks.values() if p.theme and only_payoff(p.theme))

    @property
    def used(self) -> int:
        return sum(p.quantity for p in self.picks.values())

    def count(self, role: Function) -> int:
        return sum(p.quantity for p in self.picks.values() if role in p.functions)

    def in_bucket(self, number: int) -> int:
        return sum(p.quantity for p in self.picks.values() if bucket(p.card) == number)

    def add(
        self,
        card: IndexedCard,
        roles: frozenset[Function],
        theme: CardScore | None,
        *,
        curve: bool = True,
        max_mana_value: bool = True,
    ) -> None:
        if card.name in self.picks or self.used >= self.slots:
            return
        if max_mana_value and card.mana_value > self.profile.max_mana_value:
            return
        quantity = min(
            max_copies(card, self.format_id, self.rules, self.archetype), self.slots - self.used
        )
        if "creature" in roles and "threat" not in roles:
            # Finishers do not count against the creature cap (control decks need them).
            small = sum(
                p.quantity
                for p in self.picks.values()
                if "creature" in p.functions and "threat" not in p.functions
            )
            quantity = min(quantity, self.profile.max_creatures - small)
        if curve:
            cap = math.ceil(self.profile.curve[bucket(card)] * self.slots)
            quantity = min(quantity, cap - self.in_bucket(bucket(card)))
        if quantity > 0:
            self.picks[card.name] = Pick(card, quantity, roles, theme)

    def fill(self) -> list[Pick]:
        theme_slots = math.floor(THEME_SHARE * self.slots)
        # Payoffs need something to reward: keep at most half of the theme
        # slots for cards that only reward the theme, the rest for members
        # and enablers.
        for card, roles, theme in self.candidates:
            if theme is None or self.used >= theme_slots:
                continue
            if only_payoff(theme) and self.payoffs() >= theme_slots // 2:
                continue
            self.add(card, roles, theme)
        for role, minimum in self.profile.quotas.items():
            for card, roles, theme in self.candidates:
                if self.count(role) >= minimum:
                    break
                if role in roles:
                    self.add(card, roles, theme)
        for relax in ({}, {"curve": False}, {"curve": False, "max_mana_value": False}):
            for card, roles, theme in self.candidates:
                if self.used >= self.slots:
                    break
                self.add(card, roles, theme, **relax)
        return list(self.picks.values())


def _pips(picks: Iterable[Pick], colors: Sequence[str]) -> dict[str, float]:
    pips: dict[str, float] = {}
    for pick in picks:
        cost = pick.card.mana_cost or ""
        for symbol in re.findall(r"\{([^}]+)\}", cost):
            parts = [p for p in symbol.split("/") if p in colors]
            for part in parts:
                pips[part] = pips.get(part, 0.0) + pick.quantity / len(parts)
    return pips


def _lands(
    deck: BuiltDeck,
    lands: Sequence[IndexedCard],
    rules: FormatRules,
    total: int,
) -> None:
    colors = deck.colors
    duals: list[IndexedCard] = []
    if len(colors) > 1:
        fitting = [
            land for land in lands if set(land.color_identity) == set(colors) and not is_basic(land)
        ]
        tapped_ok = deck.archetype != "aggro"
        fitting.sort(
            key=lambda land: (
                bool(ENTERS_TAPPED.search(land.text)) and not tapped_ok,
                land.edhrec_rank if land.edhrec_rank is not None else 10**9,
                land.name,
            )
        )
        duals = fitting[: len(colors)]
    remaining = total
    for land in duals:
        quantity = min(rules.max_copies, remaining - 2 * len(colors))
        if quantity <= 0:
            break
        deck.picks.append(Pick(land, quantity, frozenset(), None))
        remaining -= quantity
    pips = _pips(deck.picks, colors)
    weights = {c: pips.get(c, 0.0) + 1.0 for c in colors}
    shares = {c: remaining * weights[c] / sum(weights.values()) for c in colors}
    basics = {c: math.floor(shares[c]) for c in colors}
    leftover = remaining - sum(basics.values())
    for color in sorted(colors, key=lambda c: shares[c] - basics[c], reverse=True)[:leftover]:
        basics[color] += 1
    deck.basics = {BASIC_FOR_COLOR[c]: n for c, n in basics.items() if n > 0}


def build_deck(
    archetype: Archetype,
    colors: Sequence[str],
    ranked: Sequence[CardScore],
    pool: Sequence[IndexedCard],
    format_id: str,
    rules: FormatRules,
) -> BuiltDeck:
    """Build one deck from the theme ranking and the color-filtered card pool."""
    theme_by_name = {s.card.name: s for s in ranked}
    spells = [c for c in pool if not is_land(c) and not is_basic(c)]
    lands = [c for c in pool if is_land(c)]
    candidates = [(c, functions(c), theme_by_name.get(c.name)) for c in spells]
    top_score = max((s.score for s in ranked), default=1.0)
    filler = _Filler(archetype, rules, format_id, candidates, top_score)
    deck = BuiltDeck(archetype=archetype, colors=list(colors), picks=filler.fill())
    _lands(deck, lands, rules, rules.min_main_deck - deck.spell_count)
    return deck


def build_decks(
    tags: Sequence[Tag],
    themes: dict[str, Theme],
    cards: Sequence[IndexedCard],
    format_id: str,
    rules: FormatRules,
    colors: Sequence[str] | None = None,
    archetypes: Sequence[Archetype] = ARCHETYPES,
) -> tuple[list[str], list[BuiltDeck]]:
    legal = [
        c for c in cards if c.legalities.get(format_id) in ("Legal", "Restricted") and buildable(c)
    ]
    ranked_all = rank_cards(legal, tags, themes)
    chosen = sorted(colors, key=COLORS.index) if colors else choose_colors(ranked_all)
    pool = [c for c in legal if set(c.color_identity) <= set(chosen)]
    ranked = [s for s in ranked_all if set(s.card.color_identity) <= set(chosen)]
    decks = [build_deck(a, chosen, ranked, pool, format_id, rules) for a in archetypes]
    return chosen, decks
