"""Curated deck themes loaded from ``themes.json``."""

import json
import re
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, model_validator

THEMES_FILE = Path(__file__).with_name("themes.json")

Role = Literal["member", "enabler", "payoff"]


class ThemeRule(BaseModel):
    """One way a card can fit a theme. Exactly one matcher must be set."""

    role: Role
    weight: int
    text: str | None = None
    keywords: list[str] | None = None
    types: list[str] | None = None
    subtypes: list[str] | None = None

    @model_validator(mode="after")
    def _one_matcher(self) -> ThemeRule:
        matchers = [self.text, self.keywords, self.types, self.subtypes]
        if sum(m is not None for m in matchers) != 1:
            raise ValueError("A theme rule needs exactly one of text, keywords, types, subtypes")
        if self.text is not None:
            re.compile(self.text)
        return self

    @cached_property
    def pattern(self) -> re.Pattern[str] | None:
        if self.text is None:
            return None
        return re.compile(self.text, re.IGNORECASE | re.MULTILINE)


class Theme(BaseModel):
    id: str
    name: str
    aliases: list[str]
    rules: list[ThemeRule]


class ThemeCatalog(BaseModel):
    themes: list[Theme]


@lru_cache
def load_themes() -> ThemeCatalog:
    data = json.loads(THEMES_FILE.read_text(encoding="utf-8"))
    return ThemeCatalog.model_validate(data)


def get_theme(theme_id: str) -> Theme | None:
    return next((t for t in load_themes().themes if t.id == theme_id), None)
