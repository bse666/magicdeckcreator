"""Parse plain-text decklists (MTGA/MTGO/.txt style).

Accepted line forms: ``4 Lightning Bolt``, ``4x Lightning Bolt``,
``4 Lightning Bolt (2XM) 117`` (set and number are ignored), ``SB: 2 Duress``.
A line ``Sideboard`` (or an empty line after main deck cards, as in MTGA
exports) switches to the sideboard. ``Deck``, ``Main``, ``Companion`` headers
and ``//`` or ``#`` comments are skipped.
"""

import re
from dataclasses import dataclass

# Each piece is matched separately with simple, non-overlapping patterns so
# parsing stays linear in the line length (no catastrophic backtracking).
QUANTITY = re.compile(r"(\d{1,4})(?:[xX])?(?=\s)")
SET_CODE = re.compile(r"\([A-Za-z0-9]{1,10}\)")
MAX_LINE_LENGTH = 200
MAIN_HEADERS = {"deck", "main", "maindeck", "main deck", "companion", "commander"}
SIDE_HEADERS = {"sideboard", "side", "sb"}


@dataclass(frozen=True)
class Line:
    name: str
    quantity: int
    sideboard: bool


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


def parse_line(line: str) -> Line | None:
    """Read one card line, or return None if it is not one."""
    if len(line) > MAX_LINE_LENGTH:
        return None
    sideboard = line[:3].upper() == "SB:"
    rest = line[3:].lstrip() if sideboard else line
    match = QUANTITY.match(rest)
    if match is None:
        return None
    words = rest[match.end() :].split()
    if words and words[0] in ("x", "X"):
        words = words[1:]
    # Drop a trailing set code and collector number: "(2XM)" or "(2XM) 117".
    if len(words) >= 2 and SET_CODE.fullmatch(words[-1]):
        words = words[:-1]
    elif len(words) >= 3 and SET_CODE.fullmatch(words[-2]):
        words = words[:-2]
    if not words:
        return None
    return Line(name=" ".join(words), quantity=int(match[1]), sideboard=sideboard)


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
        parsed = parse_line(line)
        if parsed is None:
            raise DecklistError(number, raw)
        entry_board = "side" if parsed.sideboard else board
        key = (parsed.name, entry_board)
        entries[key] = entries.get(key, 0) + parsed.quantity
        if entry_board == "main":
            seen_main_card = True
    return [Entry(name, qty, b) for (name, b), qty in entries.items() if qty > 0]


def format_decklist(entries: list[Entry]) -> str:
    main = [f"{e.quantity} {e.name}" for e in entries if e.board == "main"]
    side = [f"{e.quantity} {e.name}" for e in entries if e.board == "side"]
    return "\n".join(main + (["", "Sideboard", *side] if side else [])) + "\n"
