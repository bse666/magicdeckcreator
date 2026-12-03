"""Check a deck against the rules of its format."""

from collections import Counter

from pydantic import BaseModel

from app.cards.models import Card
from app.decks.decklist import Entry
from app.formats.rules import FormatRules

BASIC_LANDS = {
    "Plains",
    "Island",
    "Swamp",
    "Mountain",
    "Forest",
    "Wastes",
    "Snow-Covered Plains",
    "Snow-Covered Island",
    "Snow-Covered Swamp",
    "Snow-Covered Mountain",
    "Snow-Covered Forest",
}
# Cards whose rules text allows any number of copies.
ANY_NUMBER = "A deck can have any number of cards named"
CAN_BE_COMMANDER = "can be your commander"
# Abilities that let two cards share the command zone ("Partner with X" is checked by name).
PAIR_KEYWORDS = ("Partner", "Friends forever", "Doctor's companion", "Choose a Background")


class Issue(BaseModel):
    code: str
    card: str | None = None
    count: int | None = None
    limit: int | None = None


class Validation(BaseModel):
    legal: bool
    main_count: int
    side_count: int
    issues: list[Issue]


def can_be_commander(card: Card) -> bool:
    front = card.type_line.split(" // ")[0]
    legendary_creature = "Legendary" in front and "Creature" in front
    return legendary_creature or CAN_BE_COMMANDER in card.oracle_text


def _pair_kind(card: Card) -> set[str]:
    kinds = {k for k in PAIR_KEYWORDS if k in card.keywords or k in card.oracle_text}
    if "Background" in card.subtypes:
        kinds.add("Background")
    if "Doctor" in card.subtypes and "Time Lord" in card.subtypes:
        kinds.add("Doctor")
    return kinds


def valid_pair(first: Card, second: Card) -> bool:
    """Whether two commanders may lead a deck together."""
    a, b = _pair_kind(first), _pair_kind(second)
    if f"Partner with {second.name}" in first.oracle_text:
        return True
    plain = {"Partner", "Friends forever"}
    if any(k in a and k in b for k in plain):
        # "Partner with X" cards only pair with X.
        return "Partner with" not in first.oracle_text + second.oracle_text
    if ("Choose a Background" in a and "Background" in b) or (
        "Choose a Background" in b and "Background" in a
    ):
        return True
    return ("Doctor's companion" in a and "Doctor" in b) or (
        "Doctor's companion" in b and "Doctor" in a
    )


def _commander_issues(
    entries: list[Entry], cards: dict[str, Card], identity: set[str], issues: list[Issue]
) -> None:
    commanders = [cards[e.name] for e in entries if e.board == "commander" and e.name in cards]
    count = sum(e.quantity for e in entries if e.board == "commander")
    if count == 0:
        issues.append(Issue(code="no_commander"))
    elif count > 2:
        issues.append(Issue(code="too_many_commanders", count=count, limit=2))
    for card in commanders:
        if not can_be_commander(card):
            issues.append(Issue(code="invalid_commander", card=card.name))
    if count == 2 and len(commanders) == 2 and not valid_pair(*commanders):
        issues.append(Issue(code="invalid_commander_pair"))
    for commander in commanders:
        identity.update(commander.color_identity)


def validate(entries: list[Entry], cards: dict[str, Card], rules: FormatRules) -> Validation:
    issues: list[Issue] = []
    main = sum(e.quantity for e in entries if e.board != "side")
    side = sum(e.quantity for e in entries if e.board == "side")
    if main < rules.min_main_deck:
        issues.append(Issue(code="main_too_small", count=main, limit=rules.min_main_deck))
    if rules.commander and main > rules.min_main_deck:
        issues.append(Issue(code="main_too_large", count=main, limit=rules.min_main_deck))
    identity: set[str] = set()
    if rules.commander:
        _commander_issues(entries, cards, identity, issues)
    elif any(e.board == "commander" for e in entries):
        issues.append(Issue(code="commander_not_allowed"))
    identity_known = rules.commander and any(
        e.board == "commander" and e.name in cards for e in entries
    )
    if side > rules.max_sideboard:
        issues.append(Issue(code="side_too_large", count=side, limit=rules.max_sideboard))

    totals: Counter[str] = Counter()
    for entry in entries:
        totals[entry.name] += entry.quantity
    for name, total in sorted(totals.items()):
        card = cards.get(name)
        if card is None:
            issues.append(Issue(code="unknown_card", card=name))
            continue
        if rules.limited:
            continue
        status = card.legalities.get(rules.id)
        unlimited = name in BASIC_LANDS or ANY_NUMBER in card.oracle_text
        if status == "Banned":
            issues.append(Issue(code="banned", card=name))
        elif status == "Restricted" and total > 1:
            issues.append(Issue(code="restricted", card=name, count=total, limit=1))
        elif status not in ("Legal", "Restricted"):
            issues.append(Issue(code="not_legal", card=name))
        if not unlimited and status != "Restricted" and total > rules.max_copies:
            issues.append(
                Issue(code="too_many_copies", card=name, count=total, limit=rules.max_copies)
            )
        if identity_known and not set(card.color_identity) <= identity:
            issues.append(Issue(code="outside_color_identity", card=name))
    return Validation(legal=not issues, main_count=main, side_count=side, issues=issues)
