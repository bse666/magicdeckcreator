"""Optional Claude integration for interpreting ideas and explaining game plans.

Everything here is used only when ANTHROPIC_API_KEY is set. Callers fall back
to the rule-based results when the assistant is disabled or a request fails.
"""

import logging
from collections.abc import Sequence
from functools import lru_cache
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from app.builder.analysis import Overview
from app.builder.roles import Function
from app.config import get_settings
from app.themes.catalog import Role, Theme
from app.themes.matching import TagKind

log = logging.getLogger(__name__)

Language = Literal["en", "de"]
Effort = Literal["low", "medium", "high"]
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


class CommanderPick(BaseModel):
    name: str = Field(description="Exact English card name.")
    reason: str = Field(
        description="One sentence on what the card does together with the commander."
    )


class CommanderAdvice(BaseModel):
    strategy: str = Field(description="Two or three sentences: the plan for this commander.")
    picks: list[CommanderPick] = Field(description="Up to twelve cards, best first.")


class CardFacts(BaseModel):
    """A card as Claude sees it."""

    name: str
    mana_cost: str | None
    type_line: str
    text: str


class CommanderFacts(CardFacts):
    mana_value: float
    color_identity: list[str]


class ThemeFacts(BaseModel):
    kind: TagKind
    value: str
    # What the commander does for the theme; empty for themes the player added.
    commander_roles: list[Role]


class DeckCardFacts(BaseModel):
    name: str
    quantity: int
    functions: list[Function]


class RoleFacts(BaseModel):
    role: str
    have: int
    need: int


class CandidateFacts(CardFacts):
    # The group the rule-based tips put the card in, e.g. "synergy:type:Goblin" or "ramp".
    group: str
    # Copies in the player's collection (None if no collection is used).
    owned: int | None


class CommanderContext(BaseModel):
    """Everything Claude needs to judge cards for a commander deck."""

    format: Literal["commander"] = "commander"
    commanders: list[CommanderFacts]
    color_identity: list[str]
    themes: list[ThemeFacts]
    deck: list[DeckCardFacts]
    roles: list[RoleFacts]
    # The player only wants cards from their collection.
    owned_only: bool
    candidates: list[CandidateFacts]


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
cards (members, enablers and payoffs of each theme) and mulligan guidance. For Commander
decks it also names the commanders with their themes and best supporting cards, and their
rules text follows the analysis: build the plan around when to cast the commander, how to
use its abilities and how the deck still works while it is gone.
Write two to four short paragraphs in {language}: the plan to win, how the turns usually
play out, which synergies to look for and what to keep in an opening hand.
Mention only cards from the analysis, with their exact names. Plain text, no markdown,
no headings, no lists."""

COMMANDER_SYSTEM = """\
You help a Magic: The Gathering player choose cards for a Commander deck (100 cards, one copy
of each card except basic lands, only cards within the commander's color identity).
You receive a JSON context: the commanders with their rules text, the color identity, the
themes the player wants, the deck so far, how many cards of each role the deck has and needs,
and candidates a rule-based search found, with their rules text.
Pick up to twelve cards to add next, best first. Judge them by the rules text: prefer cards
that work with what the commander actually does, then roles the deck still lacks. You may
name well-known cards that are not among the candidates when they fit clearly better, but
never cards that are already in the deck, banned in Commander or outside the color identity.
When owned_only is true, pick only from the candidates; otherwise prefer owned cards when
two are about equally good.
Write the strategy and every reason in {language}, addressed to the player, without markdown.
Keep card names in English, exactly as printed. Do not claim a card does something its rules
text does not say."""


class Assistant:
    def __init__(self, client: anthropic.AsyncAnthropic, model: str) -> None:
        self.client = client
        self.model = model

    async def _ask[T: BaseModel](
        self, system: str, prompt: str, output: type[T], effort: Effort = "low"
    ) -> T:
        try:
            response = await self.client.beta.messages.parse(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=output,
                output_config={"effort": effort},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.APIError as error:
            log.warning("Claude request failed: %s", error)
            raise AssistantError("api_error") from error
        except ValueError as error:
            # The answer did not match the schema.
            log.warning("Claude sent an unusable answer: %s", error)
            raise AssistantError("no_output") from error
        if response.stop_reason == "refusal":
            log.info("Claude declined the request: %s", response.stop_details)
            raise AssistantError("refused")
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise AssistantError("no_output")
        return response.parsed_output

    async def interpret(self, idea: str, language: Language, themes: list[Theme]) -> Interpretation:
        catalog = "\n".join(f"- {t.id}: {t.name} (also: {', '.join(t.aliases)})" for t in themes)
        prompt = f"Curated themes:\n{catalog}\n\nDeck idea:\n<idea>\n{idea}\n</idea>"
        system = INTERPRET_SYSTEM.format(language=LANGUAGE_NAMES[language])
        return await self._ask(system, prompt, Interpretation)

    async def game_plan(
        self, overview: Overview, language: Language, commanders: Sequence[CommanderFacts] = ()
    ) -> PlanText:
        system = PLAN_SYSTEM.format(language=LANGUAGE_NAMES[language])
        prompt = overview.model_dump_json()
        if commanders:
            texts = "\n".join(c.model_dump_json() for c in commanders)
            prompt = f"{prompt}\n\nCommanders:\n{texts}"
        return await self._ask(system, prompt, PlanText)

    async def commander_tips(
        self, context: CommanderContext, language: Language
    ) -> CommanderAdvice:
        """Rank and explain cards for a commander. Callers must check the returned names."""
        system = COMMANDER_SYSTEM.format(language=LANGUAGE_NAMES[language])
        return await self._ask(system, context.model_dump_json(), CommanderAdvice, "medium")


@lru_cache
def _assistant(api_key: str, model: str) -> Assistant:
    return Assistant(anthropic.AsyncAnthropic(api_key=api_key), model)


def get_assistant() -> Assistant | None:
    """Return the assistant, or None when no API key is configured."""
    settings = get_settings()
    if not settings.anthropic_api_key:
        return None
    return _assistant(settings.anthropic_api_key, settings.anthropic_model)
