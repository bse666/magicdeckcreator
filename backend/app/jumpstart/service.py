"""Describe, combine and deal Jumpstart packs."""

import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.builder.analysis import Overview, analyze
from app.jumpstart.models import JumpstartPack
from app.themes.catalog import Theme
from app.themes.index import CardIndex
from app.themes.matching import IndexedCard, Tag, match_tag

MIN_TYPE_CARDS = 3
MIN_THEME_CARDS = 4
DEAL_TRIES = 50


def merged_cards(packs: Sequence[JumpstartPack]) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    for pack in packs:
        for card in pack.cards:
            counts[str(card["name"])] += int(card["count"])
    return sorted(counts.items())


def detect_tags(cards: Sequence[tuple[IndexedCard, int]], themes: dict[str, Theme]) -> list[Tag]:
    """The creature type and curated theme the cards share most, if any."""
    tags: list[Tag] = []
    subtypes: Counter[str] = Counter()
    for card, count in cards:
        if "Creature" in card.types:
            subtypes.update({s: count for s in card.subtypes})
    if subtypes:
        subtype, count = subtypes.most_common(1)[0]
        if count >= MIN_TYPE_CARDS:
            tags.append(Tag("type", subtype))
    best: tuple[int, str] | None = None
    for theme_id in themes:
        tag = Tag("theme", theme_id)
        count = sum(n for card, n in cards if match_tag(card, tag, themes))
        if count >= MIN_THEME_CARDS and (best is None or count > best[0]):
            best = (count, theme_id)
    if best is not None:
        tags.append(Tag("theme", best[1]))
    return tags


@dataclass(frozen=True)
class Described:
    cards: list[tuple[str, int]]
    tags: list[Tag]
    overview: Overview


def describe(
    packs: Sequence[JumpstartPack], index: CardIndex, themes: dict[str, Theme]
) -> Described:
    cards = merged_cards(packs)
    known = [(index.by_name[name], n) for name, n in cards if name in index.by_name]
    tags = detect_tags(known, themes)
    return Described(cards, tags, analyze(known, tags, themes))


def _deal_once(
    packs: Sequence[JumpstartPack], players: int, per_player: int, rng: random.Random
) -> list[list[JumpstartPack]]:
    pool: list[JumpstartPack] = []
    hands: list[list[JumpstartPack]] = [[] for _ in range(players)]
    for _ in range(per_player):
        for hand in hands:
            if not pool:
                pool = list(packs)
                rng.shuffle(pool)
            themes = {p.theme for p in hand}
            pick = next((p for p in pool if p.theme not in themes), pool[0])
            pool.remove(pick)
            hand.append(pick)
    return hands


def _repeated_themes(hands: list[list[JumpstartPack]]) -> int:
    return sum(len(hand) - len({p.theme for p in hand}) for hand in hands)


def deal(
    packs: Sequence[JumpstartPack], players: int, per_player: int, rng: random.Random
) -> list[list[JumpstartPack]]:
    """Give each player `per_player` random packs with different themes.

    Packs are not repeated while there are enough of them; one player gets
    two packs of the same theme only when a few random tries cannot avoid it.
    """
    best = _deal_once(packs, players, per_player, rng)
    for _ in range(DEAL_TRIES):
        if _repeated_themes(best) == 0:
            break
        hands = _deal_once(packs, players, per_player, rng)
        if _repeated_themes(hands) < _repeated_themes(best):
            best = hands
    return best
