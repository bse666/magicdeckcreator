"""MCP server: lets AI clients search cards, build decks and explain synergies.

Served over streamable HTTP at /mcp when MCP_TOKEN is set; every request must
send ``Authorization: Bearer <MCP_TOKEN>``.
"""

import hmac
import uuid
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import HTTPException
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.builder.analysis import Overview, analyze
from app.builder.api import BuildRequest, DeckStats, EditCard
from app.builder.api import build as build_decks_api
from app.builder.build import Archetype
from app.builder.commander import commander_notes
from app.builder.commander_api import CommanderFound, CommanderSearch, TipsRequest, TipsResult
from app.builder.commander_api import find_commanders as find_commanders_api
from app.builder.commander_api import tips as commander_tips_api
from app.builder.commander_search import CardType, ColorMatch
from app.cards.api import CardSummary
from app.cards.api import search_cards as search_cards_api
from app.decks.decklist import (
    DecklistError,
    Entry,
    board_order,
    format_decklist,
    parse_decklist,
)
from app.decks.exports import FORMATS, ExportCard
from app.decks.service import load_cards, resolve_entries
from app.decks.validation import Validation
from app.external.sources import Link, links_for
from app.formats.api import FormatList
from app.formats.api import list_formats as list_formats_api
from app.themes.api import Color, MatchRequest, MatchResult, TagIn, ThemeOut
from app.themes.api import list_themes as list_themes_api
from app.themes.api import match_cards as match_cards_api
from app.themes.catalog import load_themes
from app.themes.index import get_card_index
from app.themes.matching import Tag

INSTRUCTIONS = """\
MagicDeckCreator builds Magic: The Gathering decks from themes and tags.
Tags are curated themes (list_themes), creature or card subtypes ("Goblin") or
keywords ("Flying"). Typical flow: list_themes or search_cards, then build_deck
for a format from list_formats, then explain_synergies or export_deck on the
decklist it returns. Decklists are plain text, one "4 Card Name" per line.
For a deck around a commander: find_commanders, then commander_tips for the themes its
rules text suggests and cards that fit, then build_deck with format "commander", that
commander and the cards you chose in `include`. Call commander_tips again with the
decklist to see which roles are still short.
external_links gives links to EDHREC, MTGGoldfish, Scryfall and Commander
Spellbook for cards, a commander or a format; this server does not read those
sites."""

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


class BuiltDeck(BaseModel):
    archetype: Archetype
    colors: list[str]
    decklist: str
    stats: DeckStats
    validation: Validation
    overview: Overview
    # Commander format: other commanders that fit the tags.
    other_commanders: list[str] = []
    # With `suggest_unowned`: cards (and copies) the collection does not hold yet.
    not_owned: dict[str, int] = {}


class CardLinks(BaseModel):
    name: str
    links: list[Link]


class ExternalLinks(BaseModel):
    cards: list[CardLinks]
    commander: CardLinks | None
    format: list[Link]
    unknown_cards: list[str]
    note: str


LINKS_NOTE = (
    "Links only: this server does not fetch or copy data from these sites. "
    "Their terms allow personal, non-commercial use."
)


class Explanation(BaseModel):
    unknown_cards: list[str]
    overview: Overview


def _tool_error(error: HTTPException) -> ToolError:
    return ToolError(f"Request failed: {error.detail}")


def create_mcp_server(sessions: Callable[[], async_sessionmaker[AsyncSession]]) -> MCPServer:
    server = MCPServer(name="MagicDeckCreator", instructions=INSTRUCTIONS)

    @server.tool(annotations=READ_ONLY)
    async def search_cards(
        query: Annotated[str, Field(min_length=2, max_length=100)],
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
    ) -> list[CardSummary]:
        """Find cards by name; tolerates typos."""
        async with sessions()() as session:
            return await search_cards_api(session, query, limit)

    @server.tool(annotations=READ_ONLY)
    async def list_formats() -> FormatList:
        """Constructed formats with deck size, copy limit and banned/restricted cards."""
        async with sessions()() as session:
            return await list_formats_api(session)

    @server.tool(annotations=READ_ONLY)
    async def list_themes() -> list[ThemeOut]:
        """Curated deck themes usable as tags (kind "theme", value = id)."""
        return await list_themes_api()

    @server.tool(annotations=READ_ONLY)
    async def find_cards(
        tags: Annotated[list[TagIn], Field(min_length=1, max_length=5)],
        format: str | None = None,
        colors: list[Color] | None = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 30,
        collection: uuid.UUID | None = None,
    ) -> MatchResult:
        """Cards that fit the tags best, with their role (member, enabler, payoff).
        With `collection` only cards of that imported collection are searched."""
        request = MatchRequest(
            tags=tags, format=format, colors=colors, limit=limit, collection=collection
        )
        async with sessions()() as session:
            try:
                return await match_cards_api(session, request)
            except HTTPException as error:
                raise _tool_error(error) from error

    @server.tool(annotations=READ_ONLY)
    async def build_deck(
        format: str,
        tags: Annotated[list[TagIn], Field(max_length=5)] = [],  # noqa: B006
        archetype: Archetype = "midrange",
        colors: Annotated[list[Color] | None, Field(min_length=1, max_length=3)] = None,
        commander: Annotated[str | None, Field(max_length=200)] = None,
        include: Annotated[list[Annotated[str, Field(max_length=200)]], Field(max_length=60)] = [],  # noqa: B006
        collection: uuid.UUID | None = None,
        suggest_unowned: bool = False,
    ) -> BuiltDeck:
        """Build a legal deck for the tags and format, with its game plan. For the
        commander format a 100-card singleton deck is built around `commander`
        (or the legendary creature that fits the tags best). Tags may be left out when a
        commander is given: its rules text then decides them. `include` names cards the
        commander deck must have. With `collection` (the id
        of an imported collection) only owned cards and basic lands are used; with
        `suggest_unowned` other cards may be added where they improve the deck (owned
        cards still come first) and are listed in `not_owned`."""
        if not tags and commander is None:
            raise ToolError("Send at least one tag or a commander")
        request = BuildRequest(
            tags=tags,
            format=format,
            colors=colors,
            archetypes=[archetype],
            commander=commander,
            include=include,
            collection=collection,
            suggest_unowned=suggest_unowned,
        )
        async with sessions()() as session:
            try:
                result = await build_decks_api(session, request)
            except HTTPException as error:
                raise _tool_error(error) from error
        variant = result.variants[0]
        entries = [Entry(c.name, c.quantity, c.board) for c in variant.cards]
        return BuiltDeck(
            archetype=variant.archetype,
            colors=variant.colors,
            decklist=format_decklist(entries),
            stats=variant.stats,
            validation=variant.validation,
            overview=variant.overview,
            other_commanders=[c.name for c in result.commander_options[1:]],
            not_owned={c.name: c.missing for c in variant.cards if c.missing > 0},
        )

    @server.tool(annotations=READ_ONLY)
    async def find_commanders(
        query: Annotated[str, Field(max_length=100)] = "",
        colors: Annotated[str, Field(pattern="^([WUBRG]{0,5}|C)$")] = "",
        collection: uuid.UUID | None = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 12,
        color_match: ColorMatch = "exact",
        tags: Annotated[list[TagIn] | None, Field(max_length=5)] = None,
        card_type: CardType | None = None,
        text: Annotated[str, Field(max_length=200)] = "",
        mana_value_min: Annotated[float | None, Field(ge=0, le=99)] = None,
        mana_value_max: Annotated[float | None, Field(ge=0, le=99)] = None,
        power_min: Annotated[float | None, Field(ge=-9, le=99)] = None,
        power_max: Annotated[float | None, Field(ge=-9, le=99)] = None,
        toughness_min: Annotated[float | None, Field(ge=-9, le=99)] = None,
        toughness_max: Annotated[float | None, Field(ge=-9, le=99)] = None,
    ) -> list[CommanderFound]:
        """Cards that can lead a Commander deck, by name (`query`; typos and other languages
        work) and by properties, which all have to fit. Without a query the best fit for
        `tags` or the most played come first. `colors` is a color identity (e.g. "BG", "C"
        for colorless): `color_match` "exact", "within" (no other colors) or "including"
        (at least these). `tags` are themes, creature types and keywords (theme ids: list_themes);
        `matches` tells how a commander fits them. `text` looks for words or "quoted
        phrases" in the English rules text. `collection` keeps only owned cards."""
        search = CommanderSearch(
            q=query,
            colors=colors,
            color_match=color_match,
            tag=[f"{t.kind}:{t.value}" for t in tags or []],
            card_type=card_type,
            text=text,
            mana_value_min=mana_value_min,
            mana_value_max=mana_value_max,
            power_min=power_min,
            power_max=power_max,
            toughness_min=toughness_min,
            toughness_max=toughness_max,
            collection=collection,
            limit=limit,
        )
        async with sessions()() as session:
            try:
                return await find_commanders_api(session, search)
            except HTTPException as error:
                raise _tool_error(error) from error

    @server.tool(annotations=READ_ONLY)
    async def commander_tips(
        commander: Annotated[str, Field(min_length=1, max_length=200)],
        decklist: Annotated[str, Field(max_length=20_000)] = "",
        tags: Annotated[list[TagIn] | None, Field(max_length=5)] = None,
        limit: Annotated[int, Field(ge=1, le=20)] = 8,
        collection: uuid.UUID | None = None,
        suggest_unowned: bool = False,
    ) -> TipsResult:
        """Cards that fit a commander and are not in the decklist yet, grouped by why: one
        group per theme (reason "feeds": gives the commander what it rewards, "rewards":
        profits from what the commander makes), then ramp, draw, removal, sweeper,
        protection and lands with how many the deck has and needs. `tags` replaces the
        themes taken from the commander's rules text."""
        entries = _parse(decklist) if decklist.strip() else []
        async with sessions()() as session:
            resolved = await resolve_entries(session, [*entries, Entry(commander, 1, "commander")])
            leaders = [e.name for e in resolved.entries if e.board == "commander"]
            if not leaders:
                raise ToolError(f"Unknown commander: {commander}")
            request = TipsRequest(
                commanders=leaders[:2],
                cards=[
                    EditCard(name=e.name, quantity=e.quantity)
                    for e in resolved.entries
                    if e.board == "main"
                ],
                tags=tags,
                limit=limit,
                collection=collection,
                suggest_unowned=suggest_unowned,
            )
            try:
                return await commander_tips_api(session, request)
            except HTTPException as error:
                raise _tool_error(error) from error

    @server.tool(annotations=READ_ONLY)
    async def explain_synergies(
        decklist: Annotated[str, Field(max_length=20_000)],
        tags: Annotated[list[TagIn], Field(max_length=5)] = [],  # noqa: B006
        archetype: Archetype | None = None,
    ) -> Explanation:
        """Game plan, key cards and synergies of a decklist (main deck only)."""
        entries = _parse(decklist)
        themes = {t.id: t for t in load_themes().themes}
        async with sessions()() as session:
            resolved = await resolve_entries(session, entries)
            index = await get_card_index(session)
        cards = [
            (index.by_name[e.name], e.quantity)
            for e in resolved.entries
            if e.board != "side" and e.name in index.by_name
        ]
        known = [Tag(t.kind, t.value) for t in tags if t.kind != "theme" or t.value in themes]
        leaders = [
            index.by_name[e.name]
            for e in resolved.entries
            if e.board == "commander" and e.name in index.by_name
        ]
        notes = commander_notes(leaders, cards, themes, index.subtype_counts, index.keyword_counts)
        return Explanation(
            unknown_cards=resolved.unknown,
            overview=analyze(cards, known, themes, archetype, notes),
        )

    @server.tool(annotations=READ_ONLY)
    async def export_deck(
        decklist: Annotated[str, Field(max_length=20_000)],
        format: str = "arena",
        name: Annotated[str, Field(max_length=100)] = "Deck",
    ) -> str:
        """Convert a decklist to a client file format: arena, txt, mtgo (.dek), dec,
        cockatrice (.cod), moxfield, archidekt or csv. Returns the file content."""
        export = FORMATS.get(format)
        if export is None:
            raise ToolError(f"Unknown export format; use one of {', '.join(FORMATS)}")
        entries = _parse(decklist)
        async with sessions()() as session:
            resolved = await resolve_entries(session, entries)
            cards = await load_cards(session, {e.name for e in resolved.entries})
        if resolved.unknown:
            raise ToolError(f"Unknown cards: {', '.join(resolved.unknown[:20])}")
        export_cards = [
            ExportCard(
                name=e.name,
                quantity=e.quantity,
                board=e.board,
                layout=cards[e.name].layout if e.name in cards else None,
                mana_cost=cards[e.name].mana_cost if e.name in cards else None,
                type_line=cards[e.name].type_line if e.name in cards else None,
            )
            for e in sorted(resolved.entries, key=board_order)
        ]
        return export.render(name, export_cards)

    @server.tool(annotations=READ_ONLY)
    async def external_links(
        cards: Annotated[list[Annotated[str, Field(max_length=200)]], Field(max_length=30)] = [],  # noqa: B006
        commander: Annotated[str | None, Field(max_length=200)] = None,
        format: Annotated[str | None, Field(max_length=30)] = None,
    ) -> ExternalLinks:
        """Links to EDHREC, MTGGoldfish, Scryfall and Commander Spellbook for cards,
        a commander (EDHREC commander page, combos) or a format (metagame). Card names
        may be in another language. The pages are not read by this server."""
        entries = [Entry(n, 1, "main") for n in cards]
        if commander:
            entries.append(Entry(commander, 1, "commander"))
        async with sessions()() as session:
            resolved = await resolve_entries(session, entries)
        found = [e.name for e in resolved.entries if e.board == "main"]
        leader = next((e.name for e in resolved.entries if e.board == "commander"), None)
        return ExternalLinks(
            cards=[CardLinks(name=n, links=links_for("card", n)) for n in found],
            commander=CardLinks(name=leader, links=links_for("commander", leader))
            if leader
            else None,
            format=links_for("format", format.lower()) if format else [],
            unknown_cards=resolved.unknown,
            note=LINKS_NOTE,
        )

    return server


def _parse(decklist: str) -> list[Entry]:
    try:
        return parse_decklist(decklist)
    except DecklistError as error:
        raise ToolError(str(error)) from error


class TokenGate:
    """ASGI wrapper: send /mcp requests with the right bearer token to the MCP app."""

    def __init__(self, app: ASGIApp, mcp_app: ASGIApp, token: str, path: str = "/mcp") -> None:
        self.app = app
        self.mcp_app = mcp_app
        self.expected = f"Bearer {token}".encode()
        self.path = path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path: str = scope.get("path", "")
        if scope["type"] != "http" or (path != self.path and not path.startswith(self.path + "/")):
            await self.app(scope, receive, send)
            return
        headers: dict[bytes, bytes] = dict(scope.get("headers", []))
        if not hmac.compare_digest(headers.get(b"authorization", b""), self.expected):
            response = JSONResponse(
                {"error": "unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": 'Bearer realm="mcp"'},
            )
            await response(scope, receive, send)
            return
        await self.mcp_app(scope, receive, send)


def mcp_asgi(server: MCPServer) -> Any:
    """The streamable HTTP app; stateless, so any worker can answer any request."""
    return server.streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True, json_response=True, host="0.0.0.0"
    )
