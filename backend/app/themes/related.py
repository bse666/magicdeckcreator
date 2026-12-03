"""Tag details and follow-up tag suggestions from the card index."""

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.themes.catalog import Theme
from app.themes.index import CardIndex
from app.themes.matching import IndexedCard, Tag, TagKind, match_tag

COLOR_ORDER = "WUBRG"
# Cards checked to estimate how common a curated theme is overall.
THEME_SAMPLE = 4000
# Top-ranked cards of the current search that related tags are taken from.
RELATED_POOL = 200
MIN_SHARED = 3


@dataclass(frozen=True, slots=True)
class TagInfo:
    kind: TagKind
    value: str
    card_count: int
    creature_share: float
    colors: list[str]
    examples: list[str]
    reminder: str | None


@dataclass(frozen=True, slots=True)
class RelatedTag:
    kind: TagKind
    value: str
    label: str
    card_count: int | None
    shared: int
    score: float


def _popular(cards: Sequence[IndexedCard], limit: int) -> list[str]:
    ranked = sorted(cards, key=lambda c: (c.edhrec_rank or 10**9, c.name))
    return [c.name for c in ranked[:limit]]


def _main_colors(cards: Sequence[IndexedCard]) -> list[str]:
    """Colors that appear in at least a third of the cards' color identities."""
    if not cards:
        return []
    counts = Counter(color for c in cards for color in c.color_identity)
    return [c for c in COLOR_ORDER if counts[c] * 3 >= len(cards)]


_infos: dict[tuple[tuple[int | None, int], Tag], TagInfo] = {}


def tag_info(index: CardIndex, tag: Tag, themes: dict[str, Theme]) -> TagInfo:
    key = (index.key, tag)
    if key not in _infos:
        if len(_infos) > 2000:
            _infos.clear()
        _infos[key] = _tag_info(index, tag, themes)
    return _infos[key]


def _tag_info(index: CardIndex, tag: Tag, themes: dict[str, Theme]) -> TagInfo:
    if tag.kind == "type":
        cards = [c for c in index.cards if tag.value in c.subtypes]
    elif tag.kind == "keyword":
        cards = [c for c in index.cards if tag.value in c.keywords]
    else:
        cards = [c for c in index.cards if match_tag(c, tag, themes) is not None]
    creatures = sum(1 for c in cards if "Creature" in c.types)
    return TagInfo(
        kind=tag.kind,
        value=tag.value,
        card_count=len(cards),
        creature_share=round(creatures / len(cards), 2) if cards else 0.0,
        colors=_main_colors(cards),
        examples=_popular(cards, 3),
        reminder=index.keyword_reminders.get(tag.value) if tag.kind == "keyword" else None,
    )


_theme_share: dict[tuple[tuple[int | None, int], str], float] = {}


def _theme_frequency(index: CardIndex, theme: Theme) -> float:
    """Share of all cards that fit a theme, estimated from an even sample."""
    key = (index.key, theme.id)
    if key not in _theme_share:
        step = max(1, len(index.cards) // THEME_SAMPLE)
        sample = index.cards[::step]
        tag = Tag("theme", theme.id)
        hits = sum(1 for c in sample if match_tag(c, tag, {theme.id: theme}) is not None)
        _theme_share[key] = hits / len(sample) if sample else 0.0
    return _theme_share[key]


def related_tags(
    index: CardIndex,
    pool: Sequence[IndexedCard],
    chosen: Sequence[Tag],
    themes: dict[str, Theme],
    limit: int,
) -> list[RelatedTag]:
    """Tags that show up much more often among `pool` than among all cards.

    `pool` is the best-fitting cards for the chosen tags; a tag shared by many of
    them but rare overall is a good next step to narrow the deck down.
    """
    if not pool or not index.cards:
        return []
    taken = {(t.kind, t.value) for t in chosen}
    total = len(index.cards)
    shared: Counter[tuple[TagKind, str]] = Counter()
    for card in pool:
        for subtype in set(card.subtypes):
            shared["type", subtype] += 1
        for keyword in set(card.keywords):
            shared["keyword", keyword] += 1
    for theme in themes.values():
        tag = Tag("theme", theme.id)
        count = sum(1 for c in pool if match_tag(c, tag, themes) is not None)
        if count:
            shared["theme", theme.id] = count

    found: list[RelatedTag] = []
    for (kind, value), count in shared.items():
        if (kind, value) in taken or count < MIN_SHARED:
            continue
        if kind == "theme":
            overall = _theme_frequency(index, themes[value])
            card_count = None
            label = themes[value].name
        else:
            counts = index.subtype_counts if kind == "type" else index.keyword_counts
            card_count = counts[value]
            overall = card_count / total
            label = value
        if overall <= 0:
            continue
        lift = (count / len(pool)) / overall
        if lift < 1.5:
            continue
        found.append(
            RelatedTag(kind, value, label, card_count, count, round(count * math.log(lift), 2))
        )
    found.sort(key=lambda r: (-r.score, r.label))
    return found[:limit]
