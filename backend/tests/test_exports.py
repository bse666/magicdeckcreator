from app.decks.exports import FORMATS, ExportCard, file_name

CARDS = [
    ExportCard("Lightning Bolt", 4, "main", "normal", "{R}", "Instant"),
    ExportCard(
        "Delver of Secrets // Insectile Aberration",
        4,
        "main",
        "transform",
        "{U}",
        "Creature — Human Wizard // Creature — Human Insect",
    ),
    ExportCard("Fire // Ice", 2, "side", "split", "{1}{R} // {1}{U}", "Instant // Instant"),
    ExportCard('Kongming, "Sleeping Dragon"', 1, "side", "normal", "{2}{W}{W}", "Creature"),
]


def render(format_id: str) -> str:
    return FORMATS[format_id].render("Izzet <Tempo> & Co", CARDS)


def test_text_formats() -> None:
    assert render("txt") == (
        "4 Lightning Bolt\n4 Delver of Secrets\n\nSideboard\n2 Fire // Ice\n"
        '1 Kongming, "Sleeping Dragon"\n'
    )
    assert render("arena").startswith("Deck\n4 Lightning Bolt\n")
    assert "SB: 2 Fire // Ice" in render("dec")
    assert "\n\nSIDEBOARD:\n2 Fire // Ice" in render("moxfield")
    assert "2x Fire // Ice [Sideboard]" in render("archidekt")


def test_cockatrice_and_mtgo_xml_are_escaped() -> None:
    import xml.etree.ElementTree as ET

    cod = ET.fromstring(render("cockatrice"))
    assert cod.findtext("deckname") == "Izzet <Tempo> & Co"
    side = cod.find("zone[@name='side']")
    assert side is not None
    assert [c.get("name") for c in side] == ["Fire // Ice", 'Kongming, "Sleeping Dragon"']
    dek = ET.fromstring(render("mtgo"))
    rows = dek.findall("Cards")
    assert rows[1].get("Name") == "Delver of Secrets"
    assert rows[2].get("Sideboard") == "true"


def test_csv() -> None:
    lines = render("csv").splitlines()
    assert lines[0] == "Count,Name,Board,Mana cost,Type"
    assert lines[4] == '1,"Kongming, ""Sleeping Dragon""",side,{2}{W}{W},Creature'


def test_file_names() -> None:
    assert file_name("Izzet <Tempo> & Co", FORMATS["cockatrice"]) == "Izzet_Tempo_Co.cod"
    assert file_name("Ärger", FORMATS["arena"]) == "rger-arena.txt"
    assert file_name("!!!", FORMATS["mtgo"]) == "deck.dek"
