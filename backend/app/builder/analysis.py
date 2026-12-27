"""Describe how a deck plays: game plan per phase, key cards and synergies."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.builder.build import Archetype, is_land
from app.builder.commander import CommanderNote
from app.builder.mana import ManaCheck, mana_check
from app.builder.roles import functions
from app.themes.catalog import Role, Theme
from app.themes.matching import IndexedCard, Tag, TagKind, match_tag

PHASE_SIZE = 4
KEY_CARDS = 5


class Synergy(BaseModel):
    kind: TagKind
    value: str
    members: list[str]
    enablers: list[str]
    payoffs: list[str]


class Overview(BaseModel):
    archetype: Archetype
    archetype_inferred: bool
    colors: list[str]
    lands: int
    spells: int
    average_mana_value: float
    curve: dict[int, int]
    interaction: dict[str, int]
    early: list[str]
    mid: list[str]
    late: list[str]
    key_cards: list[str]
    synergies: list[Synergy]
    keep_lands_min: int
    keep_lands_max: int
    mana: ManaCheck | None = None
    # Commander decks: what the commanders want and the cards that help them.
    commanders: list[CommanderNote] = []


@dataclass
class _Entry:
    card: IndexedCard
    quantity: int
    theme_score: int
    roles: dict[Tag, tuple[Role, ...]]


def infer_archetype(creatures: int, interaction: int, average_mv: float, spells: int) -> Archetype:
    if spells == 0:
        return "midrange"
    if creatures >= 0.45 * spells and average_mv <= 2.6:
        return "aggro"
    if creatures <= 0.3 * spells and interaction >= 0.3 * spells:
        return "control"
    return "midrange"


def _top(entries: Sequence[_Entry], limit: int) -> list[str]:
    ranked = sorted(
        entries,
        key=lambda e: (-e.theme_score, -e.quantity, -e.card.mana_value, e.card.name),
    )
    return [e.card.name for e in ranked[:limit]]


def analyze(
    cards: Sequence[tuple[IndexedCard, int]],
    tags: Sequence[Tag],
    themes: dict[str, Theme],
    archetype: Archetype | None = None,
    commanders: Sequence[CommanderNote] = (),
) -> Overview:
    """Summarize a main deck. ``cards`` are (card, quantity) pairs, commanders included;
    ``commanders`` are the notes from ``commander_notes``."""
    entries: list[_Entry] = []
    lands = 0
    for card, quantity in cards:
        if is_land(card):
            lands += quantity
            continue
        roles: dict[Tag, tuple[Role, ...]] = {}
        score = 0
        for tag in tags:
            if tag.kind == "theme" and tag.value not in themes:
                continue
            match = match_tag(card, tag, themes)
            if match is not None:
                roles[tag] = match.roles
                score += match.score
        entries.append(_Entry(card, quantity, score, roles))

    spells = sum(e.quantity for e in entries)
    curve = {n: 0 for n in range(1, 7)}
    interaction = {"removal": 0, "counter": 0, "sweeper": 0, "draw": 0, "ramp": 0}
    creatures = 0
    colors: set[str] = set()
    total_mv = 0.0
    for entry in entries:
        card = entry.card
        bucket = min(max(int(-(-card.mana_value // 1)), 1), 6)
        curve[bucket] += entry.quantity
        total_mv += card.mana_value * entry.quantity
        colors.update(card.color_identity)
        found = functions(card)
        creatures += entry.quantity if "creature" in found else 0
        for kind in interaction:
            if kind in found:
                interaction[kind] += entry.quantity
    average = round(total_mv / spells, 2) if spells else 0.0
    answers = interaction["removal"] + interaction["counter"] + interaction["sweeper"]
    inferred = archetype is None
    chosen = archetype or infer_archetype(creatures, answers, average, spells)

    early = [e for e in entries if e.card.mana_value <= 2]
    mid = [e for e in entries if 2 < e.card.mana_value <= 4]
    late = [e for e in entries if e.card.mana_value > 4]
    if not late:
        late = [e for e in entries if "threat" in functions(e.card)]

    synergies: list[Synergy] = []
    for tag in tags:
        with_tag = [e for e in entries if tag in e.roles]
        if not with_tag:
            continue
        synergies.append(
            Synergy(
                kind=tag.kind,
                value=tag.value,
                members=_top([e for e in with_tag if "member" in e.roles[tag]], 6),
                enablers=_top([e for e in with_tag if "enabler" in e.roles[tag]], 6),
                payoffs=_top([e for e in with_tag if "payoff" in e.roles[tag]], 6),
            )
        )

    key = sorted(
        entries,
        key=lambda e: (
            -(e.theme_score * e.quantity + (3 if "threat" in functions(e.card) else 0)),
            e.card.name,
        ),
    )
    expected = 7 * lands / (lands + spells) if lands else 0
    return Overview(
        archetype=chosen,
        archetype_inferred=inferred,
        colors=[c for c in ("W", "U", "B", "R", "G") if c in colors],
        lands=lands,
        spells=spells,
        average_mana_value=average,
        curve=curve,
        interaction=interaction,
        early=_top(early, PHASE_SIZE),
        mid=_top(mid, PHASE_SIZE),
        late=_top(late, PHASE_SIZE),
        key_cards=[e.card.name for e in key[:KEY_CARDS]],
        synergies=synergies,
        keep_lands_min=min(max(2, round(expected) - 1), 5),
        keep_lands_max=min(5, round(expected) + 2),
        mana=mana_check(cards, interaction["ramp"]),
        commanders=list(commanders),
    )
