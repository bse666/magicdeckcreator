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


def validate(entries: list[Entry], cards: dict[str, Card], rules: FormatRules) -> Validation:
    issues: list[Issue] = []
    main = sum(e.quantity for e in entries if e.board == "main")
    side = sum(e.quantity for e in entries if e.board == "side")
    if main < rules.min_main_deck:
        issues.append(Issue(code="main_too_small", count=main, limit=rules.min_main_deck))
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
    return Validation(legal=not issues, main_count=main, side_count=side, issues=issues)
