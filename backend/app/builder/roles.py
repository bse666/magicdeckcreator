"""Classify cards by what they do in a deck (independent of the theme)."""

import re
from typing import Literal

from app.themes.matching import IndexedCard

Function = Literal["creature", "removal", "sweeper", "counter", "draw", "ramp", "threat"]

_FLAGS = re.IGNORECASE | re.MULTILINE
REMOVAL = re.compile(
    r"\b(?:destroy|exile) (?:up to one )?target (?:(?:attacking|tapped|nonland|nonblack|nonartifact"
    r"|noncreature) )?(?:creature|permanent|planeswalker|artifact|enchantment)\b"
    r"(?! you (?:control|own))"
    r"|\bdeals? (?:\d+|x) damage to (?:any target|target creature|target attacking"
    r"|target creature or planeswalker|up to one target creature)\b"
    r"|\btarget creature (?:an opponent controls )?gets -\d+/-\d+"
    r"|\b(?:fights?|deals damage equal to its power to) (?:target|up to one target) creature\b"
    r"|\breturn target (?:creature|nonland permanent) to its owner's hand\b"
    r"|\btarget (?:player|opponent) sacrifices a creature\b",
    _FLAGS,
)
SWEEPER = re.compile(
    r"\b(?:destroy|exile) all (?:other )?(?:creatures|nonland permanents)\b"
    r"|\bdeals? (?:\d+|x) damage to each creature\b|\ball creatures get -\d+/-\d+",
    _FLAGS,
)
COUNTER = re.compile(r"\bcounter target (?:\w+ )?spell\b", _FLAGS)
DRAW = re.compile(
    r"\bdraws? (?:two|three|four|x) cards\b|\bdraw a card for each\b"
    r"|\bwhenever [^.]*, (?:you )?draw a card\b|\blook at the top (?:three|four|five) cards"
    r"[^.]*put (?:one|two|that card|it) into your hand\b",
    _FLAGS,
)
RAMP = re.compile(
    r"\{t\}: add (?:\{|one mana|two mana)|\bsearch your library for (?:a|up to two) basic lands?\b",
    _FLAGS,
)


def functions(card: IndexedCard) -> frozenset[Function]:
    found: set[Function] = set()
    if "Creature" in card.types:
        found.add("creature")
        if card.mana_value >= 5:
            found.add("threat")
    if "Planeswalker" in card.types:
        found.add("threat")
    text = card.text
    if REMOVAL.search(text):
        found.add("removal")
    if SWEEPER.search(text):
        found.add("sweeper")
    if COUNTER.search(text):
        found.add("counter")
    if DRAW.search(text):
        found.add("draw")
    if "Land" not in card.types and RAMP.search(text):
        found.add("ramp")
    return frozenset(found)
