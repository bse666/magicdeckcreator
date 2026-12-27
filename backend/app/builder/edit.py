"""Suggestions while editing a deck by hand.

After each change (a card added, removed, swapped or a count changed) the
editor asks what the deck needs now:

- ``needs``: gaps such as missing cards, too few lands or too little removal,
  measured against the archetype profile the deck builder uses.
- ``add``: cards that fit the deck's tags, fill those gaps or work with the
  cards just added (their themes, the creature types and keywords they care
  about).
- ``cut``: the weakest cards when the deck has more cards than it needs.
"""

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.builder.analysis import infer_archetype
from app.builder.build import (
    OWNED_BONUS,
    PROFILES,
    Archetype,
    Owned,
    Profile,
    commander_profile,
    is_basic,
    is_land,
    owns,
    popularity,
    usable,
)
from app.builder.commander import commander_tags
from app.builder.mana import mana_check
from app.builder.roles import Function, functions
from app.formats.rules import FormatRules
from app.themes.catalog import Theme
from app.themes.matching import IndexedCard, Tag, match_tag, rank_cards

Board = Literal["main", "side", "commander"]
NeedCode = Literal["cards_missing", "cards_over", "lands_short", "lands_over", "role_short"]
ReasonCode = Literal[
    "theme", "synergy", "role", "land", "off_theme", "high_cost", "unowned", "extra_land"
]

# Extra tags taken from each changed card, and changed cards looked at.
MAX_CHANGE_TAGS = 4
MAX_CHANGED = 5
# Weights of the add score parts.
THEME_WEIGHT = 6.0
SYNERGY_WEIGHT = 5.0
ROLE_WEIGHT = 3.0
# Roles that make a card worth adding only when the deck lacks them.
NEED_ROLES: tuple[Function, ...] = ("removal", "draw", "ramp", "counter", "sweeper", "creature")


@dataclass(frozen=True, slots=True)
class Need:
    code: NeedCode
    have: int
    need: int
    role: Function | None = None


@dataclass(frozen=True, slots=True)
class Reason:
    code: ReasonCode
    # The tag value, role or changed card the reason refers to.
    value: str | None = None


@dataclass(slots=True)
class AddSuggestion:
    card: IndexedCard
    score: float
    functions: frozenset[Function]
    reasons: list[Reason] = field(default_factory=list)


@dataclass(slots=True)
class CutSuggestion:
    card: IndexedCard
    quantity: int
    reasons: list[Reason]


@dataclass(slots=True)
class EditSuggestions:
    archetype: Archetype
    colors: list[str]
    target_size: int
    main_count: int
    lands: int
    target_lands: int
    needs: list[Need]
    add: list[AddSuggestion]
    cut: list[CutSuggestion]


COLOR_ORDER = "WUBRG"


def change_tags(card: IndexedCard, themes: dict[str, Theme]) -> list[Tag]:
    """Tags a card brings into the deck: its themes and the creature types it cares about."""
    found: list[Tag] = []
    for subtype in card.subtypes:
        tag = Tag("type", subtype)
        match = match_tag(card, tag, themes)
        if match is not None and ("payoff" in match.roles or "enabler" in match.roles):
            found.append(tag)
    for theme_id in themes:
        tag = Tag("theme", theme_id)
        if match_tag(card, tag, themes) is not None:
            found.append(tag)
    return found[:MAX_CHANGE_TAGS]


def _deck_colors(
    main: Sequence[tuple[IndexedCard, int]], commanders: Sequence[IndexedCard]
) -> list[str]:
    if commanders:
        identity = {c for card in commanders for c in card.color_identity}
    else:
        identity = {c for card, _ in main for c in card.color_identity}
    return [c for c in COLOR_ORDER if c in identity] or list(COLOR_ORDER)


def _profile(rules: FormatRules, archetype: Archetype) -> Profile:
    return commander_profile(archetype) if rules.commander else PROFILES[archetype]


def _role_targets(profile: Profile, rules: FormatRules) -> dict[Function, int]:
    # Profiles count for 60 cards (commander profiles for 100); scale smaller formats.
    base = 100 if rules.commander else 60
    scale = min(rules.min_main_deck / base, 1.0)
    return {role: math.floor(n * scale) for role, n in profile.quotas.items()}


def suggest_edits(
    main: Sequence[tuple[IndexedCard, int]],
    commanders: Sequence[IndexedCard],
    tags: Sequence[Tag],
    themes: dict[str, Theme],
    pool: Sequence[IndexedCard],
    rules: FormatRules,
    archetype: Archetype | None = None,
    changed: Sequence[IndexedCard] = (),
    owned: Owned = None,
    preferred: Owned = None,
    limit: int = 10,
    subtypes: Collection[str] = (),
) -> EditSuggestions:
    """Gaps of the deck, cards to add and cards to cut.

    ``main`` are the main deck (card, quantity) pairs. ``owned`` limits the
    suggestions to a collection; ``preferred`` ranks a collection's cards
    higher but allows others too. ``subtypes`` (all known card types) let the commanders'
    texts add synergies of their own."""
    target_size = rules.min_main_deck - len(commanders)
    count = sum(n for _, n in main)
    lands = sum(n for card, n in main if is_land(card))
    spells = count - lands
    role_counts: dict[Function, int] = {}
    for card, n in main:
        for role in functions(card):
            role_counts[role] = role_counts.get(role, 0) + n
    if archetype is None:
        interaction = sum(role_counts.get(r, 0) for r in ("removal", "counter", "sweeper"))
        total_mv = sum(card.mana_value * n for card, n in main if not is_land(card))
        archetype = infer_archetype(
            role_counts.get("creature", 0),
            interaction,
            total_mv / spells if spells else 0.0,
            spells,
        )
    profile = _profile(rules, archetype)
    colors = _deck_colors(main, commanders)

    check = mana_check(list(main) + [(c, 1) for c in commanders], role_counts.get("ramp", 0))
    full_size = rules.min_main_deck
    target_lands = (
        check.recommended_lands
        if check is not None and check.deck_size >= full_size - 5
        else round(profile.lands * full_size / (100 if rules.commander else 60))
    )

    needs: list[Need] = []
    if count < target_size:
        needs.append(Need("cards_missing", count, target_size))
    elif count > target_size:
        needs.append(Need("cards_over", count, target_size))
    if lands < target_lands - 1:
        needs.append(Need("lands_short", lands, target_lands))
    elif lands > target_lands + 2:
        needs.append(Need("lands_over", lands, target_lands))
    short_roles: dict[Function, int] = {}
    for role, want in _role_targets(profile, rules).items():
        have = role_counts.get(role, 0)
        if have < want:
            short_roles[role] = want - have
            needs.append(Need("role_short", have, want, role))

    in_deck = {card.name for card, _ in main} | {c.name for c in commanders}
    sources = [(c.name, change_tags(c, themes)) for c in changed[:MAX_CHANGED]]
    sources += [
        (c.name, [t.tag for t in commander_tags(c, themes, subtypes, limit=MAX_CHANGE_TAGS)])
        for c in commanders
    ]
    add = _additions(
        in_deck,
        colors,
        tags,
        themes,
        pool,
        rules,
        profile,
        sources,
        short_roles,
        lands < target_lands - 1,
        owned,
        preferred,
        limit,
    )
    cut = _cuts(main, tags, themes, profile, count - target_size, lands - target_lands, preferred)
    return EditSuggestions(
        archetype=archetype,
        colors=colors,
        target_size=target_size,
        main_count=count,
        lands=lands,
        target_lands=target_lands,
        needs=needs,
        add=add,
        cut=cut,
    )


def _additions(
    in_deck: set[str],
    colors: Sequence[str],
    tags: Sequence[Tag],
    themes: dict[str, Theme],
    pool: Sequence[IndexedCard],
    rules: FormatRules,
    profile: Profile,
    sources: Sequence[tuple[str, list[Tag]]],
    short_roles: Mapping[Function, int],
    want_lands: bool,
    owned: Owned,
    preferred: Owned,
    limit: int,
) -> list[AddSuggestion]:
    allowed = set(colors)
    candidates = [
        c
        for c in pool
        if c.name not in in_deck
        and usable(c, rules.id, owned)
        and not is_basic(c)
        and set(c.color_identity) <= allowed
        and (want_lands or not is_land(c))
        and c.mana_value <= profile.max_mana_value + 1
    ]
    theme = {s.card.name: s.score for s in rank_cards(candidates, tags, themes)} if tags else {}
    top_theme = max(theme.values(), default=1.0) or 1.0
    synergy: dict[str, tuple[float, str]] = {}
    for source_name, source_tags in sources:
        extra = [t for t in source_tags if t not in tags]
        if not extra:
            continue
        ranked = rank_cards(candidates, extra, themes)
        top = max((s.score for s in ranked), default=1.0) or 1.0
        for scored in ranked:
            value = scored.score / top
            if value > synergy.get(scored.card.name, (0.0, ""))[0]:
                synergy[scored.card.name] = (value, source_name)

    results: list[AddSuggestion] = []
    for card in candidates:
        roles = functions(card)
        reasons: list[Reason] = []
        score = 0.0
        if card.name in theme:
            score += THEME_WEIGHT * theme[card.name] / top_theme
            reasons.append(Reason("theme"))
        if card.name in synergy:
            value, works_with = synergy[card.name]
            score += SYNERGY_WEIGHT * value
            reasons.append(Reason("synergy", works_with))
        for role in NEED_ROLES:
            if role in roles and short_roles.get(role, 0) > 0:
                score += ROLE_WEIGHT * min(short_roles[role], 3) / 3 + 1.0
                reasons.append(Reason("role", role))
        if is_land(card) and len(set(card.color_identity) & allowed) >= min(2, len(allowed)):
            score += 3.0
            reasons.append(Reason("land"))
        if not reasons:
            continue
        score += popularity(card)
        if owns(preferred, card):
            score += OWNED_BONUS
        results.append(AddSuggestion(card, round(score, 2), roles, reasons))
    results.sort(key=lambda s: (-s.score, s.card.name))
    # Keep the best card for each missing role in the list, so theme cards don't crowd out
    # the removal or card draw the deck lacks.
    chosen: dict[str, AddSuggestion] = {}
    for role in [r for r in NEED_ROLES if short_roles.get(r, 0) > 0][: max(limit // 3, 1)]:
        best = next((s for s in results if role in s.functions and s.card.name not in chosen), None)
        if best is not None:
            chosen[best.card.name] = best
    for suggestion in results:
        if len(chosen) >= limit:
            break
        chosen.setdefault(suggestion.card.name, suggestion)
    return sorted(chosen.values(), key=lambda s: (-s.score, s.card.name))


def _cuts(
    main: Sequence[tuple[IndexedCard, int]],
    tags: Sequence[Tag],
    themes: dict[str, Theme],
    profile: Profile,
    over: int,
    extra_lands: int,
    preferred: Owned,
) -> list[CutSuggestion]:
    """The weakest cards when the deck is too big, lowest value first."""
    if over <= 0:
        return []
    cuts: list[CutSuggestion] = []
    if extra_lands > 0:
        basics = sorted(
            ((card, n) for card, n in main if is_basic(card)), key=lambda pair: -pair[1]
        )
        if basics:
            card, n = basics[0]
            cuts.append(CutSuggestion(card, min(n, extra_lands, over), [Reason("extra_land")]))
    spells = [(card, n) for card, n in main if not is_land(card)]
    theme = {s.card.name: s.score for s in rank_cards([c for c, _ in spells], tags, themes)}
    top_theme = max(theme.values(), default=1.0) or 1.0
    quota_roles = set(profile.quotas)
    scored: list[tuple[float, IndexedCard, list[Reason]]] = []
    for card, _ in spells:
        reasons: list[Reason] = []
        value = THEME_WEIGHT * theme.get(card.name, 0.0) / top_theme
        value += 2.0 * len(functions(card) & quota_roles)
        value += popularity(card)
        if tags and card.name not in theme:
            reasons.append(Reason("off_theme"))
        if card.mana_value > profile.max_mana_value:
            value -= 3.0
            reasons.append(Reason("high_cost"))
        if preferred is not None and not owns(preferred, card):
            value -= 2.0
            reasons.append(Reason("unowned"))
        scored.append((value, card, reasons))
    scored.sort(key=lambda item: (item[0], item[1].name))
    for _, card, reasons in scored[: max(3, min(over, 8))]:
        cuts.append(CutSuggestion(card, 1, reasons))
    return cuts
