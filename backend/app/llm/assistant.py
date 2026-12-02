"""Optional Claude integration for interpreting ideas and explaining game plans.

Everything here is used only when ANTHROPIC_API_KEY is set. Callers fall back
to the rule-based results when the assistant is disabled or a request fails.
"""

import logging
from functools import lru_cache
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from app.builder.analysis import Overview
from app.config import get_settings
from app.themes.catalog import Theme
from app.themes.matching import TagKind

log = logging.getLogger(__name__)

Language = Literal["en", "de"]
LANGUAGE_NAMES: dict[Language, str] = {"en": "English", "de": "German"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AssistantError(Exception):
    """The request could not be answered (API error, refusal or unusable output)."""


class SuggestedTag(BaseModel):
    kind: TagKind
    value: str


class Interpretation(BaseModel):
    tags: list[SuggestedTag] = Field(description="Up to five tags, most important first.")
    explanation: str = Field(description="One or two sentences for the player.")


class PlanText(BaseModel):
    paragraphs: list[str] = Field(description="Two to four short paragraphs of plain text.")


INTERPRET_SYSTEM = """\
You help players of Magic: The Gathering turn a deck idea into search tags for a deck builder.
Pick at most five tags that capture the idea, most important first:
- kind "theme": one of the curated theme ids listed by the user (use the id exactly).
- kind "type": a creature or other card subtype, e.g. "Goblin", "Dragon", "Equipment".
- kind "keyword": a keyword ability, e.g. "Flying", "Lifelink", "Convoke".
Prefer curated themes when one fits. Use English card terms for types and keywords even when
the idea is written in another language. Never invent card names.
Write the explanation in {language}, addressed to the player, without markdown."""

PLAN_SYSTEM = """\
You explain to a Magic: The Gathering player how to pilot a deck.
You receive a JSON analysis of the deck: archetype, colors, mana curve, cards grouped by
when they come down (early, mid, late), key cards, interaction counts, synergies between
cards (members, enablers and payoffs of each theme) and mulligan guidance.
Write two to four short paragraphs in {language}: the plan to win, how the turns usually
play out, which synergies to look for and what to keep in an opening hand.
Mention only cards from the analysis, with their exact names. Plain text, no markdown,
no headings, no lists."""


class Assistant:
    def __init__(self, client: anthropic.AsyncAnthropic, model: str) -> None:
        self.client = client
        self.model = model

    async def _ask[T: BaseModel](self, system: str, prompt: str, output: type[T]) -> T:
        try:
            response = await self.client.beta.messages.parse(
                model=self.model,
                max_tokens=8000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=output,
                output_config={"effort": "low"},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.APIError as error:
            log.warning("Claude request failed: %s", error)
            raise AssistantError("api_error") from error
        if response.stop_reason == "refusal":
            log.info("Claude declined the request: %s", response.stop_details)
            raise AssistantError("refused")
        if response.stop_reason == "max_tokens" or response.parsed_output is None:
            raise AssistantError("no_output")
        return response.parsed_output

    async def interpret(self, idea: str, language: Language, themes: list[Theme]) -> Interpretation:
        catalog = "\n".join(f"- {t.id}: {t.name} (also: {', '.join(t.aliases)})" for t in themes)
        prompt = f"Curated themes:\n{catalog}\n\nDeck idea:\n<idea>\n{idea}\n</idea>"
        system = INTERPRET_SYSTEM.format(language=LANGUAGE_NAMES[language])
        return await self._ask(system, prompt, Interpretation)

    async def game_plan(self, overview: Overview, language: Language) -> PlanText:
        system = PLAN_SYSTEM.format(language=LANGUAGE_NAMES[language])
        return await self._ask(system, overview.model_dump_json(), PlanText)


@lru_cache
def _assistant(api_key: str, model: str) -> Assistant:
    return Assistant(anthropic.AsyncAnthropic(api_key=api_key), model)


def get_assistant() -> Assistant | None:
    """Return the assistant, or None when no API key is configured."""
    settings = get_settings()
    if not settings.anthropic_api_key:
        return None
    return _assistant(settings.anthropic_api_key, settings.anthropic_model)
