"""Read collection exports: CSV files of common collection apps or plain card lists.

CSV files need a header with a card name column (``Name``, ``Card Name``,
``Card``) and may have a quantity column (``Count``, ``Quantity``, ``Qty``,
``Amount``); this covers Moxfield, Deckbox, ManaBox, Archidekt, Dragon Shield
and similar exports. Anything else is read like a decklist (``4 Lightning
Bolt``, optionally with set code and number); all printings of a card are
added up.
"""

import csv
import io
from collections import Counter

from app.decks.decklist import parse_line

NAME_COLUMNS = ("name", "card name", "card", "cardname", "card_name")
QUANTITY_COLUMNS = ("count", "quantity", "qty", "amount", "number")
MAX_LINES = 60_000
MAX_QUANTITY = 10_000


class CollectionFormatError(ValueError):
    def __init__(self, line_number: int, line: str) -> None:
        super().__init__(f"Line {line_number}: cannot read {line!r}")
        self.line_number = line_number
        self.line = line


def _csv_columns(header: str) -> tuple[str, str, str | None] | None:
    """Delimiter, name column and quantity column of a CSV header line, if it is one."""
    for delimiter in (",", ";", "\t"):
        if delimiter not in header:
            continue
        columns = next(csv.reader([header], delimiter=delimiter))
        lowered = {c.strip().lower(): c for c in columns}
        name = next((lowered[c] for c in NAME_COLUMNS if c in lowered), None)
        if name is None:
            continue
        quantity = next((lowered[c] for c in QUANTITY_COLUMNS if c in lowered), None)
        return delimiter, name, quantity
    return None


def _quantity(value: str | None) -> int:
    try:
        number = int((value or "1").strip() or "1")
    except ValueError:
        return 0
    return max(0, min(number, MAX_QUANTITY))


def parse_collection(text: str) -> Counter[str]:
    """Card names (as written) and how many copies of each."""
    lines = text.lstrip("﻿").splitlines()[:MAX_LINES]
    first = next((line for line in lines if line.strip()), "")
    counts: Counter[str] = Counter()
    columns = _csv_columns(first)
    if columns is not None:
        delimiter, name_column, quantity_column = columns
        reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter)
        for row in reader:
            name = (row.get(name_column) or "").strip()
            quantity = _quantity(row.get(quantity_column) if quantity_column else None)
            if name and quantity:
                counts[name] += quantity
        return counts
    for number, raw in enumerate(lines, start=1):
        line = raw.strip()
        if (
            not line
            or line.startswith(("//", "#"))
            or line.lower().rstrip(":")
            in {
                "deck",
                "sideboard",
                "commander",
                "companion",
                "maybeboard",
            }
        ):
            continue
        parsed = parse_line(line)
        if parsed is None:
            if not line[0].isdigit():
                # A bare card name counts as one copy.
                counts[line] += 1
                continue
            raise CollectionFormatError(number, raw)
        counts[parsed.name] += min(parsed.quantity, MAX_QUANTITY)
    return counts
