"""Export decks to the file formats of common Magic clients and deck sites."""

import csv
import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from xml.sax.saxutils import escape, quoteattr

# Layouts whose cards are named by both halves in game clients ("Fire // Ice").
FULL_NAME_LAYOUTS = {"split", "aftermath"}


@dataclass(frozen=True)
class ExportCard:
    name: str
    quantity: int
    board: str
    layout: str | None = None
    mana_cost: str | None = None
    type_line: str | None = None

    @property
    def client_name(self) -> str:
        """Name as game clients expect it: front face only for double-faced cards."""
        if " // " in self.name and self.layout not in FULL_NAME_LAYOUTS:
            return self.name.split(" // ")[0]
        return self.name


@dataclass(frozen=True)
class ExportFormat:
    id: str
    extension: str
    media_type: str
    render: Callable[[str, list[ExportCard]], str]


def _main(cards: list[ExportCard]) -> list[ExportCard]:
    return [c for c in cards if c.board == "main"]


def _commander(cards: list[ExportCard]) -> list[ExportCard]:
    return [c for c in cards if c.board == "commander"]


def _deck(cards: list[ExportCard]) -> list[ExportCard]:
    """Main deck with the commanders first, for clients without a commander zone."""
    return _commander(cards) + _main(cards)


def _side(cards: list[ExportCard]) -> list[ExportCard]:
    return [c for c in cards if c.board == "side"]


def _lines(cards: list[ExportCard], template: str = "{q} {n}") -> list[str]:
    return [template.format(q=c.quantity, n=c.client_name) for c in cards]


def render_text(_: str, cards: list[ExportCard]) -> str:
    commander = _lines(_commander(cards))
    lines = (["Commander", *commander, "", "Deck"] if commander else []) + _lines(_main(cards))
    if _side(cards):
        lines += ["", "Sideboard", *_lines(_side(cards))]
    return "\n".join(lines) + "\n"


def render_arena(_: str, cards: list[ExportCard]) -> str:
    commander = _lines(_commander(cards))
    lines = (["Commander", *commander, ""] if commander else []) + ["Deck", *_lines(_main(cards))]
    if _side(cards):
        lines += ["", "Sideboard", *_lines(_side(cards))]
    return "\n".join(lines) + "\n"


def render_dec(name: str, cards: list[ExportCard]) -> str:
    lines = [f"// {name}", *_lines(_deck(cards)), *_lines(_side(cards), "SB: {q} {n}")]
    return "\n".join(lines) + "\n"


def render_cockatrice(name: str, cards: list[ExportCard]) -> str:
    def zone(zone_name: str, zone_cards: list[ExportCard]) -> str:
        rows = "".join(
            f'\n    <card number="{c.quantity}" name={quoteattr(c.name)}/>' for c in zone_cards
        )
        return f'\n  <zone name="{zone_name}">{rows}\n  </zone>'

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<cockatrice_deck version="1">'
        f"\n  <deckname>{escape(name)}</deckname>\n  <comments></comments>"
        f"{zone('main', _deck(cards))}{zone('side', _side(cards))}\n</cockatrice_deck>\n"
    )


def render_mtgo(_: str, cards: list[ExportCard]) -> str:
    # MTGO expects the commander in the sideboard.
    rows = "".join(
        f'\n  <Cards CatID="0" Quantity="{c.quantity}" '
        f'Sideboard="{"false" if c.board == "main" else "true"}" '
        f'Name={quoteattr(c.client_name)} Annotation="0" />'
        for c in cards
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<Deck xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "\n  <NetDeckID>0</NetDeckID>\n  <PreconstructedDeckID>0</PreconstructedDeckID>"
        f"{rows}\n</Deck>\n"
    )


def render_csv(_: str, cards: list[ExportCard]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["Count", "Name", "Board", "Mana cost", "Type"])
    for c in cards:
        writer.writerow([c.quantity, c.name, c.board, c.mana_cost or "", c.type_line or ""])
    return buffer.getvalue()


def render_moxfield(_: str, cards: list[ExportCard]) -> str:
    lines = _lines(_deck(cards))
    if _side(cards):
        lines += ["", "SIDEBOARD:", *_lines(_side(cards))]
    return "\n".join(lines) + "\n"


def render_archidekt(_: str, cards: list[ExportCard]) -> str:
    lines = (
        _lines(_commander(cards), "{q}x {n} [Commander{{top}}]")
        + _lines(_main(cards), "{q}x {n}")
        + _lines(_side(cards), "{q}x {n} [Sideboard]")
    )
    return "\n".join(lines) + "\n"


FORMATS: dict[str, ExportFormat] = {
    f.id: f
    for f in (
        ExportFormat("txt", "txt", "text/plain", render_text),
        ExportFormat("arena", "txt", "text/plain", render_arena),
        ExportFormat("dec", "dec", "text/plain", render_dec),
        ExportFormat("cockatrice", "cod", "application/xml", render_cockatrice),
        ExportFormat("mtgo", "dek", "application/xml", render_mtgo),
        ExportFormat("csv", "csv", "text/csv", render_csv),
        ExportFormat("moxfield", "txt", "text/plain", render_moxfield),
        ExportFormat("archidekt", "txt", "text/plain", render_archidekt),
    )
}


def file_name(deck_name: str, export: ExportFormat) -> str:
    """A safe ASCII file name for the Content-Disposition header."""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", deck_name).strip("_")[:60] or "deck"
    suffix = "-arena" if export.id == "arena" else ""
    suffix = f"-{export.id}" if export.id in ("moxfield", "archidekt") else suffix
    return f"{stem}{suffix}.{export.extension}"
