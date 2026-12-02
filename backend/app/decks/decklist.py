"""Parse plain-text decklists (MTGA/MTGO/.txt style).

Accepted line forms: ``4 Lightning Bolt``, ``4x Lightning Bolt``,
``4 Lightning Bolt (2XM) 117`` (set and number are ignored), ``SB: 2 Duress``.
A line ``Sideboard`` (or an empty line after main deck cards, as in MTGA
exports) switches to the sideboard. ``Deck``, ``Main``, ``Companion`` headers
and ``//`` or ``#`` comments are skipped.
"""

import re
from dataclasses import dataclass

LINE = re.compile(
    r"^(?:(?P<sb>SB:)\s*)?(?P<qty>\d+)\s*[xX]?\s+(?P<name>.+?)(?:\s+\([A-Za-z0-9]+\)(?:\s+\S+)?)?\s*$"
)
MAIN_HEADERS = {"deck", "main", "maindeck", "main deck", "companion", "commander"}
SIDE_HEADERS = {"sideboard", "side", "sb"}


@dataclass(frozen=True)
class Entry:
    name: str
    quantity: int
    board: str


class DecklistError(ValueError):
    def __init__(self, line_number: int, line: str) -> None:
        super().__init__(f"Line {line_number}: cannot read {line!r}")
        self.line_number = line_number
        self.line = line


def parse_decklist(text: str) -> list[Entry]:
    entries: dict[tuple[str, str], int] = {}
    board = "main"
    seen_main_card = False
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        lowered = line.lower().rstrip(":")
        if not line:
            if seen_main_card and board == "main":
                board = "side"
            continue
        if line.startswith(("//", "#")) or lowered in MAIN_HEADERS:
            continue
        if lowered in SIDE_HEADERS:
            board = "side"
            continue
        match = LINE.match(line)
        if match is None:
            raise DecklistError(number, raw)
        entry_board = "side" if match["sb"] else board
        key = (match["name"].strip(), entry_board)
        entries[key] = entries.get(key, 0) + int(match["qty"])
        if entry_board == "main":
            seen_main_card = True
    return [Entry(name, qty, b) for (name, b), qty in entries.items() if qty > 0]


def format_decklist(entries: list[Entry]) -> str:
    main = [f"{e.quantity} {e.name}" for e in entries if e.board == "main"]
    side = [f"{e.quantity} {e.name}" for e in entries if e.board == "side"]
    return "\n".join(main + (["", "Sideboard", *side] if side else [])) + "\n"
