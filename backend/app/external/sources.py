"""External Magic sites as link providers.

Every source here only builds URLs; nothing requests the sites. EDHREC and
MTGGoldfish forbid automated access, so links are all they get. A source that
later allows real lookups (see docs/EXTERNAL_DATA.md) can add them behind a
setting that is off by default.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, Protocol
from urllib.parse import quote, urlencode

from pydantic import BaseModel

Target = Literal["card", "commander", "format"]


class Link(BaseModel):
    source: str
    title: str
    url: str


class ExternalSource(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def terms_url(self) -> str: ...

    def links(self, target: Target, value: str) -> list[Link]: ...


def slug(name: str) -> str:
    """EDHREC-style slug: front face, ASCII, lowercase, words joined by hyphens."""
    front = name.split(" // ")[0]
    ascii_name = unicodedata.normalize("NFKD", front).encode("ascii", "ignore").decode()
    words = re.sub(r"[^a-z0-9 -]", "", ascii_name.lower().replace("-", " ")).split()
    return "-".join(words)


@dataclass(frozen=True)
class Scryfall:
    id: str = "scryfall"
    name: str = "Scryfall"
    terms_url: str = "https://scryfall.com/docs/api"

    def links(self, target: Target, value: str) -> list[Link]:
        if target == "format":
            query = f"f:{value}"
            title = f"Cards legal in {value}"
        else:
            query = f'!"{value}"'
            title = value
        url = "https://scryfall.com/search?" + urlencode({"q": query})
        return [Link(source=self.name, title=title, url=url)]


@dataclass(frozen=True)
class Edhrec:
    id: str = "edhrec"
    name: str = "EDHREC"
    terms_url: str = "https://edhrec.com/terms"

    def links(self, target: Target, value: str) -> list[Link]:
        if target == "format":
            return []
        page = "commanders" if target == "commander" else "cards"
        url = f"https://edhrec.com/{page}/{slug(value)}"
        return [Link(source=self.name, title=f"{value} on EDHREC", url=url)]


# MTGGoldfish metagame pages exist for these format ids.
GOLDFISH_FORMATS = {"standard", "pioneer", "modern", "legacy", "vintage", "pauper"}


@dataclass(frozen=True)
class MtgGoldfish:
    id: str = "mtggoldfish"
    name: str = "MTGGoldfish"
    terms_url: str = "https://www.mtggoldfish.com/policies/terms-of-use"

    def links(self, target: Target, value: str) -> list[Link]:
        if target == "format":
            if value not in GOLDFISH_FORMATS:
                return []
            url = f"https://www.mtggoldfish.com/metagame/{value}"
            return [Link(source=self.name, title=f"{value} metagame", url=url)]
        url = "https://www.mtggoldfish.com/q?" + urlencode({"query_string": value})
        return [Link(source=self.name, title=f"{value} prices and decks", url=url)]


@dataclass(frozen=True)
class CommanderSpellbook:
    id: str = "commanderspellbook"
    name: str = "Commander Spellbook"
    terms_url: str = "https://commanderspellbook.com/about"

    def links(self, target: Target, value: str) -> list[Link]:
        if target == "format":
            return []
        query = quote(f'card:"{value}"', safe="")
        url = f"https://commanderspellbook.com/search/?q={query}"
        return [Link(source=self.name, title=f"Combos with {value}", url=url)]


SOURCES: tuple[ExternalSource, ...] = (Scryfall(), Edhrec(), MtgGoldfish(), CommanderSpellbook())


def links_for(target: Target, value: str) -> list[Link]:
    return [link for source in SOURCES for link in source.links(target, value)]
