import pytest

from app.decks.decklist import DecklistError, Entry, format_decklist, parse_decklist


def test_parses_common_formats() -> None:
    text = """Deck
4 Lightning Bolt (2XM) 117
4x Shivan Dragon
// comment
2 Lightning Bolt

Sideboard
3 Fire // Ice
SB: 1 Shivan Dragon
"""
    assert parse_decklist(text) == [
        Entry("Lightning Bolt", 6, "main"),
        Entry("Shivan Dragon", 4, "main"),
        Entry("Fire // Ice", 3, "side"),
        Entry("Shivan Dragon", 1, "side"),
    ]


def test_blank_line_starts_sideboard_like_mtga() -> None:
    assert parse_decklist("4 Lightning Bolt\n\n2 Shivan Dragon\n") == [
        Entry("Lightning Bolt", 4, "main"),
        Entry("Shivan Dragon", 2, "side"),
    ]


def test_reports_unreadable_line() -> None:
    with pytest.raises(DecklistError) as error:
        parse_decklist("4 Lightning Bolt\nLightning Bolt\n")
    assert error.value.line_number == 2


def test_round_trip() -> None:
    entries = [Entry("Lightning Bolt", 4, "main"), Entry("Fire // Ice", 2, "side")]
    assert parse_decklist(format_decklist(entries)) == entries
