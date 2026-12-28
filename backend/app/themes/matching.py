"""Score how well cards fit a set of themes and tags.

A tag is a curated theme (``theme``), a card subtype such as a creature type
(``type``) or a keyword ability (``keyword``). Every match has a role:

- ``member``: the card is part of the theme (a Goblin for "Goblin").
- ``enabler``: the card makes the theme happen (creates Goblin tokens).
- ``payoff``: the card rewards the theme ("Goblins you control get +1/+1").
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal

from app.themes.catalog import Role, Theme

TagKind = Literal["theme", "type", "keyword"]

REMINDER_TEXT = re.compile(r"\([^)]*\)")
IRREGULAR_PLURALS = {
    "Elf": "Elves",
    "Dwarf": "Dwarves",
    "Wolf": "Wolves",
    "Werewolf": "Werewolves",
    "Mouse": "Mice",
    "Ox": "Oxen",
    "Fungus": "Fungi",
    "Cyclops": "Cyclopes",
    "Sphinx": "Sphinxes",
    "Child": "Children",
    "Thief": "Thieves",
}
MULTI_TAG_BONUS = 0.25
ROLE_ORDER: tuple[Role, ...] = ("member", "enabler", "payoff")


@dataclass(frozen=True, slots=True)
class Tag:
    kind: TagKind
    value: str


@dataclass(slots=True)
class IndexedCard:
    """The card fields theme matching needs, kept in memory."""

    name: str
    mana_cost: str | None
    mana_value: float
    type_line: str
    color_identity: list[str]
    types: list[str]
    subtypes: list[str]
    keywords: list[str]
    legalities: dict[str, str]
    edhrec_rank: int | None
    scryfall_oracle_id: str | None
    text: str = field(default="")
    power: str | None = None
    toughness: str | None = None

    @classmethod
    def build(
        cls, *, name: str, oracle_text: str, face_names: Iterable[str] = (), **fields: object
    ) -> IndexedCard:
        card = cls(name=name, **fields)  # type: ignore[arg-type]
        card.text = normalize_text(oracle_text, [name, *face_names])
        return card


@dataclass(frozen=True, slots=True)
class TagMatch:
    tag: Tag
    roles: tuple[Role, ...]
    score: int


@dataclass(frozen=True, slots=True)
class CardScore:
    card: IndexedCard
    score: float
    matches: tuple[TagMatch, ...]


def normalize_text(oracle_text: str, names: Sequence[str]) -> str:
    """Drop reminder text and replace the card's own names with CARDNAME."""
    text = REMINDER_TEXT.sub("", oracle_text)
    for name in sorted({n for n in names if n}, key=len, reverse=True):
        text = text.replace(name, "CARDNAME")
    return text


def plural(word: str) -> str:
    if word in IRREGULAR_PLURALS:
        return IRREGULAR_PLURALS[word]
    if word.endswith(("s", "x", "ch", "sh")):
        return word + "es"
    if word.endswith("y") and word[-2:-1] not in "aeiou":
        return word[:-1] + "ies"
    return word + "s"


@lru_cache(maxsize=512)
def _word_pattern(word: str) -> re.Pattern[str]:
    forms = sorted({word, plural(word)}, key=len, reverse=True)
    alternatives = "|".join(re.escape(form) for form in forms)
    return re.compile(rf"(?<![\w-])(?:{alternatives})(?![\w-])", re.IGNORECASE)


@lru_cache(maxsize=512)
def _token_pattern(word: str) -> re.Pattern[str]:
    escaped = re.escape(word)
    return re.compile(rf"\b{escaped}\b[^.]*?\btokens?\b", re.IGNORECASE)


def _match_theme(card: IndexedCard, theme: Theme) -> tuple[set[Role], int]:
    roles: set[Role] = set()
    score = 0
    for rule in theme.rules:
        hit = False
        if rule.pattern is not None:
            hit = rule.pattern.search(card.text) is not None
        elif rule.keywords is not None:
            hit = any(k in card.keywords for k in rule.keywords)
        elif rule.types is not None:
            hit = any(t in card.types for t in rule.types)
        elif rule.subtypes is not None:
            hit = any(s in card.subtypes for s in rule.subtypes)
        if hit:
            roles.add(rule.role)
            score += rule.weight
    return roles, score


def _match_type(card: IndexedCard, subtype: str) -> tuple[set[Role], int]:
    roles: set[Role] = set()
    score = 0
    if subtype in card.subtypes:
        roles.add("member")
        score += 3
    elif "Changeling" in card.keywords and "Creature" in card.types:
        roles.add("member")
        score += 2
    if _word_pattern(subtype).search(card.text):
        if _token_pattern(subtype).search(card.text):
            roles.add("enabler")
            score += 3
        else:
            roles.add("payoff")
            score += 4
    return roles, score


def _match_keyword(card: IndexedCard, keyword: str) -> tuple[set[Role], int]:
    if keyword in card.keywords:
        return {"member"}, 3
    if _word_pattern(keyword.lower()).search(card.text):
        return {"payoff"}, 3
    return set(), 0


def match_tag(card: IndexedCard, tag: Tag, themes: dict[str, Theme]) -> TagMatch | None:
    if tag.kind == "theme":
        roles, score = _match_theme(card, themes[tag.value])
    elif tag.kind == "type":
        roles, score = _match_type(card, tag.value)
    else:
        roles, score = _match_keyword(card, tag.value)
    if not roles:
        return None
    ordered = tuple(r for r in ROLE_ORDER if r in roles)
    return TagMatch(tag=tag, roles=ordered, score=score)


def score_card(
    card: IndexedCard, tags: Sequence[Tag], themes: dict[str, Theme]
) -> CardScore | None:
    """Sum the tag scores; cards that fit several tags get a synergy bonus."""
    matches = tuple(m for tag in tags if (m := match_tag(card, tag, themes)) is not None)
    if not matches:
        return None
    total = sum(m.score for m in matches) * (1 + MULTI_TAG_BONUS * (len(matches) - 1))
    return CardScore(card=card, score=total, matches=matches)


def rank_cards(
    cards: Iterable[IndexedCard], tags: Sequence[Tag], themes: dict[str, Theme]
) -> list[CardScore]:
    """Score all cards and order them by score, then popularity, then name."""
    scored = [s for card in cards if (s := score_card(card, tags, themes)) is not None]
    scored.sort(
        key=lambda s: (
            -s.score,
            s.card.edhrec_rank if s.card.edhrec_rank is not None else 10**9,
            s.card.name,
        )
    )
    return scored
