"""Filter possible commanders by their properties: colors, themes, text and numbers."""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from app.builder.build import buildable, can_lead
from app.builder.commander import FORMAT_ID, ROLE_STRENGTH, rewards_type, staple
from app.themes.catalog import Theme
from app.themes.matching import IndexedCard, Tag, TagMatch, match_tag

ColorMatch = Literal["exact", "within", "including"]
CardType = Literal["Artifact", "Creature", "Enchantment", "Planeswalker"]
# A card type that is only mentioned, e.g. as part of a name, says less than a reward for it.
MENTION_SCALE = 0.6
# A commander that has a keyword is what a search for the keyword is after.
KEYWORD_STRENGTH = 2.5
# How much being played a lot counts next to fitting the tags.
STAPLE_WEIGHT = 2.0
TERM = re.compile(r'"([^"]+)"|(\S+)')


@dataclass(frozen=True, slots=True)
class Range:
    """Bounds are inclusive; None is open."""

    low: float | None = None
    high: float | None = None

    def holds(self, value: float | None) -> bool:
        if self.low is None and self.high is None:
            return True
        return (
            value is not None
            and (self.low is None or value >= self.low)
            and (self.high is None or value <= self.high)
        )


@dataclass(frozen=True, slots=True)
class CommanderFilter:
    # None: any colors; an empty set: colorless.
    colors: frozenset[str] | None = None
    color_match: ColorMatch = "exact"
    # The commander has to fit every tag.
    tags: tuple[Tag, ...] = ()
    card_type: CardType | None = None
    # Words (or "quoted phrases") that all have to be in the English rules text.
    text: str = ""
    mana_value: Range = Range()
    power: Range = Range()
    toughness: Range = Range()


@dataclass(frozen=True, slots=True)
class FoundCommander:
    card: IndexedCard
    matches: tuple[TagMatch, ...]


def _number(value: str | None) -> float | None:
    """Power or toughness as a number; None for values such as "*" or "1+*"."""
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def _text_patterns(text: str) -> list[re.Pattern[str]]:
    """One pattern per word or phrase; a word also finds longer forms ("draw", "draws")."""
    terms = (phrase or word.strip('"') for phrase, word in TERM.findall(text))
    return [
        re.compile(rf"(?<!\w){re.escape(term.strip())}", re.IGNORECASE)
        for term in terms
        if term.strip()
    ]


def _fits_colors(card: IndexedCard, wanted: CommanderFilter) -> bool:
    if wanted.colors is None:
        return True
    identity = set(card.color_identity)
    if wanted.color_match == "within":
        return identity <= wanted.colors
    if wanted.color_match == "including":
        return identity >= wanted.colors
    return identity == wanted.colors


def _strength(match: TagMatch) -> float:
    if match.tag.kind == "keyword" and "member" in match.roles:
        return KEYWORD_STRENGTH
    return max(ROLE_STRENGTH[role] for role in match.roles)


def _tag_fit(card: IndexedCard, match: TagMatch) -> float:
    strength = _strength(match)
    if match.tag.kind == "type" and not rewards_type(card, match.tag.value):
        strength *= MENTION_SCALE
    return strength + 0.1 * match.score


def _score(found: FoundCommander) -> float:
    fit = sum(_tag_fit(found.card, m) for m in found.matches)
    return fit + STAPLE_WEIGHT * staple(found.card)


def search_commanders(
    cards: Iterable[IndexedCard],
    wanted: CommanderFilter,
    themes: dict[str, Theme],
    *,
    keep_order: bool = False,
) -> list[FoundCommander]:
    """Commanders with all wanted properties. The best fit for the tags comes first, then
    the most played; ``keep_order`` keeps the order of ``cards`` (e.g. of a name search)."""
    patterns = _text_patterns(wanted.text)
    found: list[FoundCommander] = []
    for card in cards:
        if not can_lead(card, FORMAT_ID) or not buildable(card):
            continue
        if not _fits_colors(card, wanted):
            continue
        # Only the front face can be the commander.
        if wanted.card_type and wanted.card_type not in card.type_line.split(" // ")[0]:
            continue
        if not (
            wanted.mana_value.holds(card.mana_value)
            and wanted.power.holds(_number(card.power))
            and wanted.toughness.holds(_number(card.toughness))
        ):
            continue
        if patterns:
            # The placeholder for the card's own name is not part of its text.
            text = card.text.replace("CARDNAME", "~")
            if not all(p.search(text) for p in patterns):
                continue
        matches = _all_matches(card, wanted.tags, themes)
        if matches is not None:
            found.append(FoundCommander(card, matches))
    if not keep_order:
        found.sort(
            key=lambda f: (
                -_score(f) if wanted.tags else 0.0,
                f.card.edhrec_rank if f.card.edhrec_rank is not None else 10**9,
                f.card.name,
            )
        )
    return found


def _all_matches(
    card: IndexedCard, tags: Sequence[Tag], themes: dict[str, Theme]
) -> tuple[TagMatch, ...] | None:
    matches: list[TagMatch] = []
    for tag in tags:
        match = match_tag(card, tag, themes)
        if match is None:
            return None
        if tag.kind == "type" and "payoff" not in match.roles and rewards_type(card, tag.value):
            # Makes and counts the type, e.g. "a Goblin token for each Goblin you control".
            match = replace(match, roles=(*match.roles, "payoff"))
        matches.append(match)
    return tuple(matches)
