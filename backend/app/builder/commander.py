"""Commander-first deck building: what a commander wants, and the cards that fit it.

``commander_tags`` reads the commander's rules text and turns it into the same tags
the theme finder uses, with the commander's own role for each tag. ``commander_tips``
then groups the cards that complement those roles (a commander that rewards Goblins
wants Goblins, one that makes tokens wants cards that reward tokens) and the cards
every commander deck needs: ramp, card draw, removal, board wipes, protection, lands.
"""

import math
import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel

from app.builder.build import (
    BASIC_FOR_COLOR,
    COLORS,
    OWNED_BONUS,
    Archetype,
    Owned,
    commander_profile,
    is_basic,
    is_land,
    owns,
    popularity,
    usable,
)
from app.builder.mana import BASIC_TYPES
from app.builder.roles import Function, functions
from app.themes.catalog import Role, Theme
from app.themes.matching import MULTI_TAG_BONUS, IndexedCard, Tag, TagKind, match_tag, plural

FORMAT_ID = "commander"
MAX_TAGS = 5
# How much each role of the commander says about the deck it wants.
ROLE_STRENGTH: dict[Role, float] = {"payoff": 3.0, "enabler": 2.0, "member": 0.5}
# Themes a single useful ability already matches; they rarely are a whole game plan.
WEAK_THEMES = frozenset({"control", "ramp", "blink"})
# Subtypes that say nothing about the deck, or that a curated theme covers.
IGNORED_TYPES = frozenset(BASIC_FOR_COLOR.values()) | {
    "Aura",
    "Blood",
    "Clue",
    "Equipment",
    "Gold",
    "Junk",
    "Map",
    "Powerstone",
    "Shard",
    "Treasure",
}
CAPITALIZED = re.compile(r"(?<![\w-])[A-Z][a-z]+")
CARES_ABOUT_KEYWORD = (
    r"\b(?:creatures?|permanents?|spells?|cards?)(?: you (?:control|cast))? with {}\b"
)
# Phrases that reward having cards of a type, e.g. "number of Goblins", "Elves you control".
REWARDS_TYPE = (
    r"\b(?:number of|for each|each|other|another|whenever an?|untapped) (?:{0})\b"
    r"(?! creature token)"
    r"|\b(?:{0}) (?:creatures |permanents )?you control\b"
    r"|\b(?:{0})(?: creature)? (?:spells?|cards?)\b"
)
# A type that only appears on the tokens a commander makes says little about the deck.
TOKEN_TYPE_SCALE = 0.6
# EDHREC ranks grow fast in meaning: rank 1 to 100 are format staples.
RANK_SCALE = 20_000
# A complementary role (enabler for a payoff commander and vice versa) counts more.
COMPLEMENT = 1.5

# Cares about Auras or Equipment (the "equipment" theme) in other words than the theme's rules.
ATTACHMENTS = re.compile(r"\b(?:Auras?|Equipment)\b")

PROTECTION = re.compile(
    r"\b(?:equipped creature|enchanted creature|target (?:creature|permanent) you control"
    r"|(?:creatures|permanents) you control)\b[^.]*\b(?:hexproof|shroud|indestructible"
    r"|protection from|phases? out)\b",
    re.IGNORECASE,
)

BASIC_NAMES = "|".join(BASIC_TYPES)
# Fetch lands name two basic land types, e.g. "for an Island or Swamp card".
FETCHED = re.compile(rf"[Ss]earch your library for an? (?:{BASIC_NAMES}) or (?:{BASIC_NAMES}) card")
ANY_OF_YOUR_COLORS = "commander's color identity"

GroupId = Literal["synergy", "ramp", "draw", "removal", "sweeper", "protection", "lands"]
TipCode = Literal["feeds", "rewards", "shares", "role", "protects", "fixing", "staple"]
ROLE_GROUPS: tuple[tuple[GroupId, Function], ...] = (
    ("ramp", "ramp"),
    ("draw", "draw"),
    ("removal", "removal"),
    ("sweeper", "sweeper"),
)
SWEEPERS_WANTED = 3
PROTECTION_WANTED = 3


@dataclass(frozen=True, slots=True)
class CommanderTag:
    tag: Tag
    # What the commander itself does for the tag (empty for tags the player added).
    roles: tuple[Role, ...]
    strength: float


@dataclass(frozen=True, slots=True)
class TipReason:
    code: TipCode
    tag: Tag | None = None
    role: Function | None = None


@dataclass(slots=True)
class Tip:
    card: IndexedCard
    score: float
    functions: frozenset[Function]
    reasons: list[TipReason]


@dataclass(slots=True)
class TipGroup:
    id: GroupId
    tips: list[Tip]
    tag: Tag | None = None
    # Copies the deck has and usually wants (role groups only).
    have: int | None = None
    need: int | None = None


@dataclass(slots=True)
class CommanderTips:
    colors: list[str]
    tags: list[CommanderTag]
    groups: list[TipGroup] = field(default_factory=list)


class CommanderTheme(BaseModel):
    kind: TagKind
    value: str


class CommanderNote(BaseModel):
    """What the commander means for a deck's game plan."""

    name: str
    mana_value: float
    color_identity: list[str]
    themes: list[CommanderTheme]
    # Cards of the deck that work best with the commander.
    support: list[str]


@lru_cache(maxsize=4)
def _type_words(subtypes: frozenset[str]) -> dict[str, str]:
    words: dict[str, str] = {}
    for subtype in sorted(subtypes - IGNORED_TYPES):
        words.setdefault(subtype, subtype)
        words.setdefault(plural(subtype), subtype)
    return words


def _mentioned_types(card: IndexedCard, subtypes: Collection[str]) -> list[str]:
    """Card types named in the rules text; types are always capitalized there."""
    words = _type_words(frozenset(subtypes))
    found = (words.get(word) for word in CAPITALIZED.findall(card.text))
    return list(dict.fromkeys(t for t in found if t is not None))


def _mentioned_keywords(card: IndexedCard, keywords: Iterable[str]) -> list[str]:
    if " with " not in card.text:
        return []
    return [
        k
        for k in keywords
        if re.search(
            CARES_ABOUT_KEYWORD.format(re.escape(k.lower())), card.text, flags=re.IGNORECASE
        )
    ]


def _rewards_type(card: IndexedCard, subtype: str) -> bool:
    forms = "|".join(re.escape(form) for form in (plural(subtype), subtype))
    return re.search(REWARDS_TYPE.format(forms), card.text) is not None


def staple(card: IndexedCard) -> float:
    """0..1 for how much the card is played, on a log scale that tells staples apart."""
    if card.edhrec_rank is None:
        return 0.0
    rank = min(max(card.edhrec_rank, 1), RANK_SCALE)
    return 1 - math.log(rank) / math.log(RANK_SCALE)


def commander_tags(
    commander: IndexedCard,
    themes: dict[str, Theme],
    subtypes: Collection[str],
    keywords: Collection[str] = (),
    limit: int = MAX_TAGS,
) -> list[CommanderTag]:
    """Tags for a deck around the commander, the most telling ones first."""
    found: list[CommanderTag] = []

    def consider(tag: Tag, scale: float = 1.0) -> None:
        match = match_tag(commander, tag, themes)
        if match is None:
            return
        strength = max(ROLE_STRENGTH[role] for role in match.roles) * scale
        found.append(CommanderTag(tag, match.roles, round(strength + 0.1 * match.score, 2)))

    for subtype in _mentioned_types(commander, subtypes):
        tag = Tag("type", subtype)
        match = match_tag(commander, tag, themes)
        if match is not None and _rewards_type(commander, subtype):
            strength = ROLE_STRENGTH["payoff"] + 0.1 * match.score
            found.append(
                CommanderTag(tag, tuple(dict.fromkeys((*match.roles, "payoff"))), strength)
            )
        else:
            consider(tag, TOKEN_TYPE_SCALE)
    for theme_id in themes:
        consider(Tag("theme", theme_id), 0.5 if theme_id in WEAK_THEMES else 1.0)
    equipment = Tag("theme", "equipment")
    if ATTACHMENTS.search(commander.text) and all(t.tag != equipment for t in found):
        found.append(CommanderTag(equipment, ("payoff",), ROLE_STRENGTH["payoff"]))
    for keyword in _mentioned_keywords(commander, keywords):
        if keyword != "Flying":  # the "flyers" theme covers it
            consider(Tag("keyword", keyword))
    telling = [t for t in found if t.roles != ("member",)]
    if not telling:
        # The text names no theme: fall back to what the commander itself is.
        for subtype in commander.subtypes:
            consider(Tag("type", subtype))
        telling = found
    telling.sort(key=lambda t: -t.strength)
    return telling[:limit]


def chosen_tags(derived: Sequence[CommanderTag], tags: Sequence[Tag] | None) -> list[CommanderTag]:
    """The tags to give tips for: the player's choice, or all the commander suggests."""
    if tags is None:
        return list(derived)
    by_tag = {t.tag: t for t in derived}
    return [by_tag.get(tag, CommanderTag(tag, (), 2.0)) for tag in dict.fromkeys(tags)]


def _fit(
    card: IndexedCard, wanted: CommanderTag, themes: dict[str, Theme]
) -> tuple[float, TipReason] | None:
    """How well a card complements the commander on one tag."""
    match = match_tag(card, wanted.tag, themes)
    if match is None:
        return None
    code: TipCode = "shares"
    if "payoff" in wanted.roles and ("member" in match.roles or "enabler" in match.roles):
        code = "feeds"
    elif "enabler" in wanted.roles and "payoff" in match.roles:
        code = "rewards"
    score = match.score * wanted.strength * (1.0 if code == "shares" else COMPLEMENT)
    return score, TipReason(code, wanted.tag)


def _fits(
    card: IndexedCard, tags: Sequence[CommanderTag], themes: dict[str, Theme]
) -> dict[Tag, tuple[float, TipReason]]:
    return {t.tag: fit for t in tags if (fit := _fit(card, t, themes)) is not None}


def _total(fits: dict[Tag, tuple[float, TipReason]]) -> float:
    return sum(score for score, _ in fits.values()) * (1 + MULTI_TAG_BONUS * max(len(fits) - 1, 0))


def _is_fixing(card: IndexedCard, identity: set[str]) -> bool:
    return len(identity) > 1 and (
        ANY_OF_YOUR_COLORS in card.text or len(set(card.color_identity)) > 1
    )


def _useful_land(card: IndexedCard, identity: set[str]) -> bool:
    """Leave out lands whose only point is colors the commander does not have."""
    fetched = FETCHED.search(card.text)
    if fetched is not None:
        colors = {color for name, color in BASIC_TYPES.items() if name in fetched.group()}
        return len(identity) > 1 and bool(colors & identity)
    return len(identity) > 1 or (
        ANY_OF_YOUR_COLORS not in card.text and "{T}: Add one mana of any color" not in card.text
    )


def protects(card: IndexedCard) -> bool:
    return PROTECTION.search(card.text) is not None


def commander_tips(
    commanders: Sequence[IndexedCard],
    main: Sequence[tuple[IndexedCard, int]],
    tags: Sequence[CommanderTag],
    themes: dict[str, Theme],
    pool: Sequence[IndexedCard],
    archetype: Archetype | None = None,
    owned: Owned = None,
    preferred: Owned = None,
    limit: int = 8,
) -> CommanderTips:
    """Cards that fit the commander, grouped by why they fit.

    ``main`` is the deck so far; its cards are not suggested again. ``owned`` limits
    the tips to a collection, ``preferred`` only ranks a collection's cards higher.
    Each card appears once, in the first group it is good enough for."""
    identity = {c for card in commanders for c in card.color_identity}
    colors = sorted(identity, key=COLORS.index)
    in_deck = {c.name for c in commanders} | {card.name for card, _ in main}
    candidates = [
        card
        for card in pool
        if set(card.color_identity) <= identity
        and card.name not in in_deck
        and not is_basic(card)
        and usable(card, FORMAT_ID, owned)
    ]
    roles = {card.name: functions(card) for card in candidates}
    fits = {card.name: _fits(card, tags, themes) for card in candidates if not is_land(card)}
    totals = {name: _total(found) for name, found in fits.items() if found}
    top_total = max(totals.values(), default=1.0) or 1.0
    used: set[str] = set()

    def bonus(card: IndexedCard) -> float:
        return OWNED_BONUS if owns(preferred, card) else 0.0

    def reasons(card: IndexedCard, first: TipReason | None = None) -> list[TipReason]:
        found = [first] if first else []
        found += [r for _, r in fits.get(card.name, {}).values() if r not in found]
        found += [
            TipReason("role", role=role)
            for _, role in ROLE_GROUPS
            if role in roles[card.name] and TipReason("role", role=role) not in found
        ]
        if protects(card) and TipReason("protects") not in found:
            found.append(TipReason("protects"))
        return found

    def group(
        group_id: GroupId,
        scored: Iterable[tuple[float, IndexedCard, TipReason]],
        tag: Tag | None = None,
        have: int | None = None,
        need: int | None = None,
    ) -> TipGroup:
        best = sorted(
            (item for item in scored if item[1].name not in used),
            key=lambda item: (-item[0], item[1].name),
        )[:limit]
        used.update(card.name for _, card, _ in best)
        tips = [
            Tip(card, round(score, 2), roles[card.name], reasons(card, reason))
            for score, card, reason in best
        ]
        return TipGroup(group_id, tips, tag, have, need)

    groups: list[TipGroup] = []
    for wanted in tags:
        hits = [
            (c, fits[c.name][wanted.tag]) for c in candidates if wanted.tag in fits.get(c.name, {})
        ]
        top = max((score for _, (score, _) in hits), default=1.0) or 1.0
        groups.append(
            group(
                "synergy",
                (
                    (
                        5.0 * score / top
                        + 3.0 * totals[card.name] / top_total
                        + 4.0 * staple(card)
                        - 0.4 * max(card.mana_value - 5, 0)
                        + bonus(card),
                        card,
                        reason,
                    )
                    for card, (score, reason) in hits
                ),
                wanted.tag,
            )
        )

    profile = commander_profile(archetype or "midrange")
    in_main = [(card, functions(card), n) for card, n in main]

    def role_score(card: IndexedCard) -> float:
        fit = totals.get(card.name, 0.0) / top_total
        return 8.0 * staple(card) + 3.0 * fit - 0.3 * card.mana_value + bonus(card)

    for group_id, role in ROLE_GROUPS:
        need = profile.quotas.get(role, 0)
        groups.append(
            group(
                group_id,
                (
                    (role_score(card), card, TipReason("role", role=role))
                    for card in candidates
                    if role in roles[card.name] and not is_land(card)
                ),
                have=sum(n for _, found, n in in_main if role in found),
                need=max(need, SWEEPERS_WANTED) if role == "sweeper" else need,
            )
        )
    groups.append(
        group(
            "protection",
            (
                (role_score(card), card, TipReason("protects"))
                for card in candidates
                if protects(card) and not is_land(card)
            ),
            have=sum(n for card, _, n in in_main if protects(card)),
            need=PROTECTION_WANTED,
        )
    )
    groups.append(
        group(
            "lands",
            (
                (
                    8.0 * staple(card) + (4.0 if _is_fixing(card, identity) else 0.0) + bonus(card),
                    card,
                    TipReason("fixing" if _is_fixing(card, identity) else "staple"),
                )
                for card in candidates
                if is_land(card) and _useful_land(card, identity)
            ),
            have=sum(n for card, _, n in in_main if is_land(card)),
            need=profile.lands,
        )
    )
    return CommanderTips(colors, list(tags), [g for g in groups if g.tips])


NOTE_THEMES = 3
NOTE_SUPPORT = 5


def commander_notes(
    commanders: Sequence[IndexedCard],
    main: Sequence[tuple[IndexedCard, int]],
    themes: dict[str, Theme],
    subtypes: Collection[str],
    keywords: Collection[str] = (),
) -> list[CommanderNote]:
    """The commanders' themes and best supporting cards, for the game plan."""
    names = {c.name for c in commanders}
    notes: list[CommanderNote] = []
    for commander in commanders:
        tags = commander_tags(commander, themes, subtypes, keywords, NOTE_THEMES)
        scored = [
            (_total(_fits(card, tags, themes)), card)
            for card, _ in main
            if card.name not in names and not is_land(card)
        ]
        best = sorted(
            (item for item in scored if item[0] > 0),
            key=lambda item: (-item[0], -popularity(item[1]), item[1].name),
        )
        notes.append(
            CommanderNote(
                name=commander.name,
                mana_value=commander.mana_value,
                color_identity=sorted(commander.color_identity, key=COLORS.index),
                themes=[CommanderTheme(kind=t.tag.kind, value=t.tag.value) for t in tags],
                support=[card.name for _, card in best[:NOTE_SUPPORT]],
            )
        )
    return notes
