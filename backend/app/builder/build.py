"""Build 60-card decks (or 100-card commander decks) from theme matches.

The builder is rule-based and deterministic:

1. Pick colors (given by the user, or the colors the best theme cards share).
2. For each archetype (aggro, midrange, control) fill the non-land slots
   greedily: theme cards first, then role quotas (creatures, removal, card
   draw, ...), then the best remaining cards, all within a mana curve.
3. Add lands: dual lands for multicolor decks, basic lands split by the
   colored mana symbols of the spells.

Commander decks first pick a commander (the best theme match that can lead
a deck, or the one asked for); its color identity limits the card pool, and
every card is a single copy.
"""

import math
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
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
# Extended collection builds: how much an owned card is preferred over an unowned one.
OWNED_BONUS = 4.0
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


COMMANDER_LANDS: dict[Archetype, int] = {"aggro": 34, "midrange": 36, "control": 37}
COMMANDER_OPTIONS = 8


def commander_profile(archetype: Archetype) -> Profile:
    """A 100-card singleton version of an archetype profile, with more ramp and card draw."""
    base = PROFILES[archetype]
    quotas: dict[Function, int] = {role: round(n * 1.6) for role, n in base.quotas.items()}
    quotas["ramp"] = max(quotas.get("ramp", 0), 10)
    quotas["draw"] = max(quotas.get("draw", 0), 8)
    quotas["removal"] = max(quotas.get("removal", 0), 8)
    bonus = {**base.bonus, "ramp": base.bonus.get("ramp", 0.0) + 1.0}
    return replace(
        base,
        lands=COMMANDER_LANDS[archetype],
        quotas=quotas,
        max_creatures=round(base.max_creatures * 1.6),
        bonus=bonus,
    )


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
    commander: Pick | None = None
    # Spell slots no fitting card was found for (filled with basic lands instead).
    missing: int = 0

    @property
    def spell_count(self) -> int:
        return sum(p.quantity for p in self.picks if "Land" not in p.card.types)

    @property
    def card_count(self) -> int:
        own = 1 if self.commander else 0
        return own + sum(p.quantity for p in self.picks) + sum(self.basics.values())


def is_land(card: IndexedCard) -> bool:
    return "Land" in card.types and len(card.types) == 1


def is_basic(card: IndexedCard) -> bool:
    return card.type_line.startswith(("Basic ", "Basic Snow "))


def playable(card: IndexedCard, format_id: str, colors: Iterable[str]) -> bool:
    return card.legalities.get(format_id) in ("Legal", "Restricted") and set(
        card.color_identity
    ) <= set(colors)


def choose_colors(
    ranked: Sequence[CardScore], limit: int = 60, fallback: Sequence[IndexedCard] = ()
) -> list[str]:
    """Pick one or two colors that the best theme cards share.

    Without colored theme cards, the colors of the ``fallback`` cards (e.g. the
    spells a collection holds) decide."""
    weight: dict[str, float] = {}
    for scored in [s for s in ranked if not is_land(s.card)][:limit]:
        identity = scored.card.color_identity
        for color in identity:
            weight[color] = weight.get(color, 0.0) + scored.score / len(identity)
    if not weight:
        for card in fallback:
            if is_land(card):
                continue
            for color in card.color_identity:
                weight[color] = weight.get(color, 0.0) + 1 / len(card.color_identity)
    if not weight:
        return ["R"]
    ordered = sorted(weight, key=lambda c: (-weight[c], COLORS.index(c)))
    first = ordered[0]
    if len(ordered) > 1 and weight[ordered[1]] >= 0.35 * weight[first]:
        return sorted(ordered[:2], key=COLORS.index)
    return [first]


Owned = dict[str, int] | None


def owns(owned: Owned, card: IndexedCard) -> bool:
    """Whether a collection holds the card (basic lands are always at hand)."""
    return owned is not None and (is_basic(card) or owned.get(card.name, 0) > 0)


def usable(card: IndexedCard, format_id: str, owned: Owned = None) -> bool:
    """Legal, buildable and (when building from a collection) owned; basic lands always are."""
    if card.legalities.get(format_id) not in ("Legal", "Restricted") or not buildable(card):
        return False
    return owned is None or is_basic(card) or owned.get(card.name, 0) > 0


def can_lead(card: IndexedCard, format_id: str) -> bool:
    """Whether the card can be a commander (legal legendary creature or says so)."""
    if card.legalities.get(format_id) != "Legal":
        return False
    front = card.type_line.split(" // ")[0]
    return ("Legendary" in front and "Creature" in front) or "can be your commander" in card.text


def choose_commanders(
    ranked: Sequence[CardScore],
    legal: Sequence[IndexedCard],
    format_id: str,
    colors: Sequence[str] | None = None,
    preferred: Owned = None,
) -> list[IndexedCard]:
    """Commanders that fit the tags best, best first (most popular ones if none match).

    With ``preferred`` (a collection), owned commanders come first."""

    def fits(card: IndexedCard) -> bool:
        return not colors or set(card.color_identity) == set(colors)

    seen: set[str] = set()
    found: list[IndexedCard] = []
    scored = sorted(
        (s for s in ranked if can_lead(s.card, format_id) and fits(s.card)),
        key=lambda s: (
            -(s.score + popularity(s.card) + (OWNED_BONUS if owns(preferred, s.card) else 0)),
            s.card.name,
        ),
    )
    popular = sorted(
        (c for c in legal if can_lead(c, format_id) and fits(c)),
        key=lambda c: (
            not owns(preferred, c),
            c.edhrec_rank if c.edhrec_rank is not None else 10**9,
            c.name,
        ),
    )
    for card in [s.card for s in scored] + popular:
        if card.name not in seen and buildable(card):
            seen.add(card.name)
            found.append(card)
        if len(found) >= COMMANDER_OPTIONS:
            break
    return found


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
        profile: Profile | None = None,
        slots: int | None = None,
        owned: Owned = None,
        preferred: Owned = None,
    ) -> None:
        self.owned = owned
        self.preferred = preferred
        self.archetype = archetype
        self.profile = profile or PROFILES[archetype]
        self.rules = rules
        self.format_id = format_id
        self.slots = slots if slots is not None else rules.min_main_deck - self.profile.lands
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
        if owns(self.preferred, card):
            value += OWNED_BONUS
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
        if self.owned is not None:
            quantity = min(quantity, self.owned.get(card.name, 0))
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

    def force(self, names: Collection[str]) -> None:
        """Put the cards the player asked for into the deck, before anything else."""
        for card, roles, theme in self.candidates:
            if card.name in names and self.used < self.slots:
                self.picks[card.name] = Pick(card, 1, roles, theme)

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
    owned: Owned = None,
    preferred: Owned = None,
    include: Collection[str] = (),
) -> None:
    colors = deck.colors
    for land in lands:
        if land.name in include and not is_basic(land) and total > 0:
            deck.picks.append(Pick(land, 1, frozenset(), None))
            total -= 1
    lands = [land for land in lands if land.name not in include]
    if not colors:
        # Colorless commanders: Wastes make the colorless mana.
        deck.basics = {"Wastes": total} if total > 0 else {}
        return
    duals: list[IndexedCard] = []
    if len(colors) > 1:
        if rules.commander:
            # Every land that makes two or more of the commander's colors, plus Command Tower.
            fitting = [
                land
                for land in lands
                if not is_basic(land)
                and (
                    (len(land.color_identity) > 1 and set(land.color_identity) <= set(colors))
                    or land.name == "Command Tower"
                )
            ]
        else:
            fitting = [
                land
                for land in lands
                if set(land.color_identity) == set(colors) and not is_basic(land)
            ]
        tapped_ok = deck.archetype != "aggro"
        fitting.sort(
            key=lambda land: (
                preferred is not None and not owns(preferred, land),
                bool(ENTERS_TAPPED.search(land.text)) and not tapped_ok,
                land.edhrec_rank if land.edhrec_rank is not None else 10**9,
                land.name,
            )
        )
        duals = fitting[: min(4 * len(colors), 14) if rules.commander else len(colors)]
    remaining = total
    for land in duals:
        quantity = min(rules.max_copies, remaining - 2 * len(colors))
        if owned is not None:
            quantity = min(quantity, owned.get(land.name, 0))
        if quantity <= 0:
            continue
        deck.picks.append(Pick(land, quantity, frozenset(), None))
        remaining -= quantity
    pips = _pips([*deck.picks, *([deck.commander] if deck.commander else [])], colors)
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
    commander: IndexedCard | None = None,
    owned: Owned = None,
    preferred: Owned = None,
    include: Collection[str] = (),
) -> BuiltDeck:
    """Build one deck from the theme ranking and the color-filtered card pool.

    ``owned`` limits the deck to a collection; ``preferred`` only favors its cards.
    ``include`` names cards the deck must have."""
    theme_by_name = {s.card.name: s for s in ranked}
    spells = [
        c
        for c in pool
        if not is_land(c) and not is_basic(c) and (commander is None or c.name != commander.name)
    ]
    lands = [c for c in pool if is_land(c)]
    candidates = [(c, functions(c), theme_by_name.get(c.name)) for c in spells]
    top_score = max((s.score for s in ranked), default=1.0)
    size = rules.min_main_deck - (1 if commander else 0)
    profile = commander_profile(archetype) if commander else PROFILES[archetype]
    filler = _Filler(
        archetype,
        rules,
        format_id,
        candidates,
        top_score,
        profile,
        size - profile.lands,
        owned,
        preferred,
    )
    filler.force(include)
    deck = BuiltDeck(archetype=archetype, colors=list(colors), picks=filler.fill())
    deck.missing = max(filler.slots - filler.used, 0)
    if commander:
        deck.commander = Pick(commander, 1, functions(commander), theme_by_name.get(commander.name))
    # Count every pick: modal cards with a land face fill a spell slot but are no "spell".
    _lands(
        deck, lands, rules, size - sum(p.quantity for p in deck.picks), owned, preferred, include
    )
    return deck


@dataclass(frozen=True)
class Budget:
    """A price limit in EUR for a whole deck; basic lands and unpriced cards count as free,
    and so do the copies a collection (``owned``) already holds."""

    limit: float
    prices: Mapping[str, float]
    owned: Mapping[str, int] = field(default_factory=dict)

    def price(self, card: IndexedCard) -> float:
        """Price of one more copy; owned cards cost nothing (the builder caps or marks
        copies beyond the owned ones)."""
        if is_basic(card) or self.owned.get(card.name, 0) > 0:
            return 0.0
        return self.prices.get(card.name, 0.0)

    def total(self, deck: BuiltDeck) -> float:
        picks = [*deck.picks, *([deck.commander] if deck.commander else [])]
        return round(
            sum(
                (0.0 if is_basic(p.card) else self.prices.get(p.card.name, 0.0))
                * max(p.quantity - self.owned.get(p.card.name, 0), 0)
                for p in picks
            ),
            2,
        )


BUDGET_TRIES = 12
BUDGET_STEP = 0.7


def _within_budget(
    budget: Budget | None,
    build: Callable[[Callable[[IndexedCard], bool]], BuiltDeck],
    include: Collection[str] = (),
) -> BuiltDeck:
    """Build, then rebuild without the priciest cards until the deck fits the budget.

    Cards the player asked for (``include``) stay whatever they cost."""
    deck = build(lambda _: True)
    if budget is None:
        return deck
    for _ in range(BUDGET_TRIES):
        if budget.total(deck) <= budget.limit:
            break
        priciest = max(
            (budget.price(p.card) for p in deck.picks if p.card.name not in include), default=0.0
        )
        if priciest <= 0:
            break
        cap = priciest * BUDGET_STEP
        deck = build(
            lambda card, cap=cap: card.name in include or budget.price(card) <= cap  # type: ignore[misc]
        )
    return deck


def build_decks(
    tags: Sequence[Tag],
    themes: dict[str, Theme],
    cards: Sequence[IndexedCard],
    format_id: str,
    rules: FormatRules,
    colors: Sequence[str] | None = None,
    archetypes: Sequence[Archetype] = ARCHETYPES,
    owned: Owned = None,
    budget: Budget | None = None,
    preferred: Owned = None,
) -> tuple[list[str], list[BuiltDeck]]:
    legal = [c for c in cards if usable(c, format_id, owned)]
    ranked_all = rank_cards(legal, tags, themes)
    owned_pool = legal if owned is not None else ()
    chosen = (
        sorted(colors, key=COLORS.index) if colors else choose_colors(ranked_all, 60, owned_pool)
    )
    pool = [c for c in legal if set(c.color_identity) <= set(chosen)]
    ranked = [s for s in ranked_all if set(s.card.color_identity) <= set(chosen)]

    def builder(archetype: Archetype) -> Callable[[Callable[[IndexedCard], bool]], BuiltDeck]:
        return lambda ok: build_deck(
            archetype,
            chosen,
            [s for s in ranked if ok(s.card)],
            [c for c in pool if ok(c)],
            format_id,
            rules,
            owned=owned,
            preferred=preferred,
        )

    decks = [_within_budget(budget, builder(a)) for a in archetypes]
    return chosen, decks


class UnknownCommanderError(ValueError):
    pass


def build_commander_decks(
    tags: Sequence[Tag],
    themes: dict[str, Theme],
    cards: Sequence[IndexedCard],
    format_id: str,
    rules: FormatRules,
    colors: Sequence[str] | None = None,
    archetypes: Sequence[Archetype] = ARCHETYPES,
    commander_name: str | None = None,
    owned: Owned = None,
    budget: Budget | None = None,
    preferred: Owned = None,
    include: Collection[str] = (),
) -> tuple[list[str], list[BuiltDeck], list[IndexedCard]]:
    """Commander decks: the requested or best-fitting commander leads every variant.

    ``include`` names cards every variant must have; ones that are not legal, outside the
    color identity or not in ``owned`` are left out.
    Returns the colors, the decks and the commanders that fit the tags best.
    """
    legal = [c for c in cards if usable(c, format_id, owned)]
    ranked_all = rank_cards(legal, tags, themes)
    options = choose_commanders(ranked_all, legal, format_id, colors, preferred)
    if commander_name is not None:
        commander = next(
            (c for c in legal if c.name == commander_name and can_lead(c, format_id)), None
        )
        if commander is None:
            raise UnknownCommanderError(commander_name)
        others = [c for c in options if c.name != commander.name]
        options = [commander, *others[: COMMANDER_OPTIONS - 1]]
    elif options:
        commander = options[0]
    else:
        raise UnknownCommanderError("")
    chosen = sorted(commander.color_identity, key=COLORS.index)
    pool = [c for c in legal if set(c.color_identity) <= set(chosen)]
    ranked = [s for s in ranked_all if set(s.card.color_identity) <= set(chosen)]

    def builder(archetype: Archetype) -> Callable[[Callable[[IndexedCard], bool]], BuiltDeck]:
        return lambda ok: build_deck(
            archetype,
            chosen,
            [s for s in ranked if ok(s.card)],
            [c for c in pool if ok(c)],
            format_id,
            rules,
            commander,
            owned,
            preferred,
            include,
        )

    decks = [_within_budget(budget, builder(a), include) for a in archetypes]
    return chosen, decks, options


PRIMARY_TYPES = ("Creature", "Planeswalker", "Instant", "Sorcery", "Artifact", "Enchantment")


@dataclass(frozen=True)
class Alternative:
    card: IndexedCard
    score: float
    functions: frozenset[Function]
    theme: CardScore | None


def _primary_type(card: IndexedCard) -> str | None:
    return next((t for t in PRIMARY_TYPES if t in card.types), None)


def alternatives(
    target: IndexedCard,
    in_deck: Iterable[str],
    tags: Sequence[Tag],
    themes: dict[str, Theme],
    cards: Sequence[IndexedCard],
    format_id: str,
    colors: Sequence[str],
    limit: int = 8,
    owned: Owned = None,
    max_price: tuple[Mapping[str, float], float] | None = None,
    preferred: Owned = None,
) -> list[Alternative]:
    """Cards that could replace ``target``: same job (functions, card type, mana value),
    a good fit for the deck's tags, legal in the format and within its colors.

    ``max_price`` is (EUR prices by name, limit): only cards with a known price up to
    the limit are suggested."""
    excluded = set(in_deck) | {target.name}
    allowed = set(colors)
    land = is_land(target)
    pool = [
        c
        for c in cards
        if c.name not in excluded
        and usable(c, format_id, owned)
        and not is_basic(c)
        and is_land(c) == land
        and set(c.color_identity) <= allowed
        and (max_price is None or max_price[0].get(c.name, math.inf) <= max_price[1])
    ]
    theme_by_name = {s.card.name: s for s in rank_cards(pool, tags, themes)} if tags else {}
    top_theme = max((s.score for s in theme_by_name.values()), default=1.0) or 1.0
    wanted = functions(target)
    kind = _primary_type(target)
    results: list[Alternative] = []
    for card in pool:
        roles = functions(card)
        theme = theme_by_name.get(card.name)
        score = 6.0 * (theme.score / top_theme) if theme else 0.0
        shared = len(wanted & roles)
        score += 3.0 * shared - (2.0 if wanted and not shared else 0.0)
        score += 1.5 if _primary_type(card) == kind else 0.0
        score -= 0.6 * abs(card.mana_value - target.mana_value)
        score += popularity(card)
        if owns(preferred, card):
            score += OWNED_BONUS
        if land:
            # Lands: prefer ones that make the deck's colors.
            score += 2.0 * len(set(card.color_identity) & allowed)
        results.append(Alternative(card, round(score, 2), roles, theme))
    results.sort(key=lambda a: (-a.score, a.card.name))
    return results[:limit]
