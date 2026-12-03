from app.external.sources import links_for, slug


def test_slug() -> None:
    assert slug("Atraxa, Praetors' Voice") == "atraxa-praetors-voice"
    assert slug("Séance") == "seance"
    assert slug("Delver of Secrets // Insectile Aberration") == "delver-of-secrets"
    assert slug("Lim-Dûl's Vault") == "lim-duls-vault"


def test_format_links_only_where_pages_exist() -> None:
    assert {link.source for link in links_for("format", "limited")} == {"Scryfall"}
    assert {link.source for link in links_for("format", "pauper")} == {"Scryfall", "MTGGoldfish"}
