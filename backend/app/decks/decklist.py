"""Parse plain-text decklists (MTGA/MTGO/.txt style).

Accepted line forms: ``4 Lightning Bolt``, ``4x Lightning Bolt``,
``4 Lightning Bolt (2XM) 117`` (set and number are ignored), ``SB: 2 Duress``.
A line ``Sideboard`` (or an empty line after main deck cards, as in MTGA
exports) switches to the sideboard. A ``Commander`` header starts the
commander board, which ends at ``Deck``/``Main`` or an empty line. A
``Companion`` header starts the sideboard. ``//`` or ``#`` comments are skipped.
"""

import re
from dataclasses import dataclass

# Each piece is matched separately with simple, non-overlapping patterns so
# parsing stays linear in the line length (no catastrophic backtracking).
QUANTITY = re.compile(r"(\d{1,4})(?:[xX])?(?=\s)")
SET_CODE = re.compile(r"\([A-Za-z0-9]{1,10}\)")
MAX_LINE_LENGTH = 200
MAIN_HEADERS = {"deck", "main", "maindeck", "main deck"}
SIDE_HEADERS = {"sideboard", "side", "sb", "companion"}
COMMANDER_HEADERS = {"commander", "commanders"}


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
    seen_commander = False
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        lowered = line.lower().rstrip(":")
        if not line:
            if seen_main_card and board == "main":
                board = "side"
            elif seen_commander and board == "commander":
                board = "main"
            continue
        if line.startswith(("//", "#")):
            continue
        if lowered in MAIN_HEADERS:
            board = "main"
            continue
        if lowered in COMMANDER_HEADERS:
            board = "commander"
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
        elif entry_board == "commander":
            seen_commander = True
    return [Entry(name, qty, b) for (name, b), qty in entries.items() if qty > 0]


def format_decklist(entries: list[Entry]) -> str:
    def lines(board: str) -> list[str]:
        return [f"{e.quantity} {e.name}" for e in entries if e.board == board]

    commander, main, side = lines("commander"), lines("main"), lines("side")
    head = ["Commander", *commander, "", "Deck"] if commander else []
    return "\n".join(head + main + (["", "Sideboard", *side] if side else [])) + "\n"


BOARD_ORDER = ("commander", "main", "side")


def board_order(entry: Entry) -> tuple[int, str]:
    """Sort key: commanders, then main deck, then sideboard, each by name."""
    return BOARD_ORDER.index(entry.board), entry.name
