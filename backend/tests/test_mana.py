"""Mana check: land count, color sources and curve warnings."""

from app.builder.mana import color_pips, land_colors, mana_check, recommended_lands
from app.themes.matching import IndexedCard


def card(
    name: str,
    mana_cost: str | None = None,
    mana_value: float = 0,
    type_line: str = "Creature — Bear",
    subtypes: list[str] | None = None,
    text: str = "",
) -> IndexedCard:
    types = [t for t in ("Land", "Creature", "Instant") if t in type_line]
    return IndexedCard.build(
        name=name,
        oracle_text=text,
        mana_cost=mana_cost,
        mana_value=mana_value,
        type_line=type_line,
        color_identity=[],
        types=types,
        subtypes=subtypes or [],
        keywords=[],
        legalities={},
        edhrec_rank=None,
        scryfall_oracle_id=None,
    )


FOREST = card("Forest", type_line="Basic Land — Forest", subtypes=["Forest"])
ISLAND = card("Island", type_line="Basic Land — Island", subtypes=["Island"])
DUAL = card("Dual", type_line="Land", text="{T}: Add {G} or {U}.")
PRISM = card("Prism", type_line="Land", text="{T}: Add one mana of any color.")
WILDS = card(
    "Wilds",
    type_line="Land",
    text="{T}, Sacrifice CARDNAME: Search your library for a basic land card.",
)
FETCH = card(
    "Fetch",
    type_line="Land",
    text="Pay 1 life, Sacrifice CARDNAME: Search your library for a Forest or Island card.",
)
BEAR = card("Bear", "{1}{G}", 2)
OGRE = card("Ogre", "{2}{G}{G}", 4)
DRAKE = card("Drake", "{1}{U}", 2)


def test_land_colors_and_pips() -> None:
    assert land_colors(FOREST) == ["G"]
    assert land_colors(DUAL) == ["U", "G"]
    assert land_colors(PRISM) == list("WUBRG")
    assert land_colors(WILDS) == list("WUBRG")
    assert land_colors(FETCH) == ["U", "G"]
    assert land_colors(BEAR) == []
    assert color_pips("{2}{G}{G}{W/U}{B/P}") == {"G": 2}


def test_recommended_lands_scale_with_deck_size_and_curve() -> None:
    assert recommended_lands(60, 3.0, 0) == 24
    assert recommended_lands(60, 2.0, 0) < 24
    assert recommended_lands(40, 3.0, 0) == 17
    assert 34 <= recommended_lands(100, 3.0, 8) <= 37


def test_mono_green_deck_is_fine() -> None:
    check = mana_check([(FOREST, 24), (BEAR, 24), (OGRE, 12)])
    assert check is not None
    assert check.issues == []
    assert check.sources == {"G": 24}


def test_too_few_lands_and_sources_with_swap_suggestion() -> None:
    check = mana_check([(ISLAND, 15), (FOREST, 4), (BEAR, 20), (OGRE, 12), (DRAKE, 9)])
    assert check is not None
    codes = {i.code: i for i in check.issues}
    assert codes["too_few_lands"].have == 19
    green = next(i for i in check.issues if i.code == "too_few_sources" and i.color == "G")
    assert green.have == 4
    assert green.need == 16
    # Islands have spare sources, but not enough to cover twelve missing Forests.
    assert green.swap_from is None
    blue = [i for i in check.issues if i.color == "U"]
    assert blue == []


def test_swap_suggestion_when_other_color_has_spare_sources() -> None:
    # A blue splash at four mana needs only ten Islands.
    big_drake = card("Big Drake", "{3}{U}", 4)
    check = mana_check([(ISLAND, 16), (FOREST, 8), (BEAR, 30), (big_drake, 6)])
    assert check is not None
    green = next(i for i in check.issues if i.code == "too_few_sources")
    assert (green.color, green.have, green.need, green.swap_from) == ("G", 8, 13, "U")


def test_curve_warnings() -> None:
    check = mana_check([(FOREST, 24), (OGRE, 36)])
    assert check is not None
    assert {i.code for i in check.issues} >= {"few_early_plays", "high_curve"}


def test_small_decks_are_not_checked() -> None:
    assert mana_check([(FOREST, 5), (BEAR, 5)]) is None
