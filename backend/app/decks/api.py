"""HTTP API for saved decks.

Viewing a deck needs only its id. Changing or deleting it needs the secret
edit token returned on creation, sent in the ``X-Edit-Token`` header.
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.builder.analysis import Overview, analyze
from app.builder.build import Archetype
from app.builder.commander import commander_notes
from app.builder.mana import land_colors
from app.cards.models import Card
from app.collections.models import Collection
from app.config import get_settings
from app.db import get_session
from app.decks.decklist import (
    DecklistError,
    Entry,
    board_order,
    format_decklist,
    parse_decklist,
)
from app.decks.exports import FORMATS, ExportCard, file_name
from app.decks.models import Deck
from app.decks.service import (
    entries_of,
    get_deck,
    load_cards,
    new_edit_token,
    resolve_entries,
    set_cards,
    token_matches,
)
from app.decks.validation import Validation, validate
from app.formats.rules import get_rules
from app.games.models import Game
from app.games.service import current_player, game_by_code, touch
from app.themes.api import TagIn
from app.themes.catalog import load_themes
from app.themes.index import get_card_index
from app.themes.matching import Tag

router = APIRouter(prefix="/api/decks", tags=["decks"])

Session = Annotated[AsyncSession, Depends(get_session)]
EditToken = Annotated[str | None, Header(alias="X-Edit-Token")]

MAX_ENTRIES = 250


class CardEntry(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(ge=1, le=250)
    board: Literal["main", "side", "commander"] = "main"


class DeckInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    format: str
    notes: str = Field(default="", max_length=10_000)
    cards: list[CardEntry] | None = Field(default=None, max_length=MAX_ENTRIES)
    decklist: str | None = Field(default=None, max_length=50_000)
    # Tags and archetype the deck was built for. None on update keeps the stored values.
    tags: list[TagIn] | None = Field(default=None, max_length=5)
    archetype: Archetype | None = None
    # Create the deck inside this open game (the browser must have joined it).
    game_code: str | None = Field(default=None, max_length=12)
    # The collection the deck is built from; on update, leaving it out keeps the stored one
    # and null clears it.
    collection_id: uuid.UUID | None = None
    # With a collection: suggest cards it lacks too. None on update keeps the stored value.
    suggest_unowned: bool | None = None

    @model_validator(mode="after")
    def one_card_source(self) -> DeckInput:
        if (self.cards is None) == (self.decklist is None):
            raise ValueError("Send either cards or decklist")
        return self


class DeckCardOut(BaseModel):
    name: str
    quantity: int
    board: str
    mana_cost: str | None
    mana_value: float | None
    type_line: str | None
    scryfall_oracle_id: str | None
    # Lands: the colors of mana they make, for the opening hand simulation.
    produces: list[str] = []
    # Decks with a collection: copies the collection holds (basic lands count as owned).
    owned: int | None = None


class DeckOut(BaseModel):
    id: uuid.UUID
    name: str
    format: str
    notes: str
    created_at: datetime
    updated_at: datetime
    cards: list[DeckCardOut]
    decklist: str
    validation: Validation | None
    tags: list[TagIn]
    archetype: Archetype | None
    overview: Overview | None
    game_code: str | None = None
    game_name: str | None = None
    collection_id: uuid.UUID | None = None
    collection_name: str | None = None
    suggest_unowned: bool = False


class DeckCreated(DeckOut):
    edit_token: str


class DeckSummary(BaseModel):
    id: uuid.UUID
    name: str
    format: str
    updated_at: datetime
    main_count: int
    side_count: int


async def _entries_from_input(session: AsyncSession, data: DeckInput) -> list[Entry]:
    if get_rules(data.format) is None:
        raise HTTPException(status_code=422, detail={"code": "unknown_format"})
    if data.decklist is not None:
        try:
            raw = parse_decklist(data.decklist)
        except DecklistError as error:
            raise HTTPException(
                status_code=422,
                detail={"code": "decklist_line", "line": error.line_number, "text": error.line},
            ) from error
    else:
        raw = [Entry(c.name.strip(), c.quantity, c.board) for c in data.cards or []]
    if len(raw) > MAX_ENTRIES:
        raise HTTPException(status_code=422, detail={"code": "too_many_entries"})
    resolved = await resolve_entries(session, raw)
    if resolved.unknown:
        raise HTTPException(
            status_code=422, detail={"code": "unknown_cards", "cards": resolved.unknown}
        )
    return resolved.entries


async def _deck_out(session: AsyncSession, deck: Deck) -> DeckOut:
    entries = entries_of(deck)
    cards = await load_cards(session, {e.name for e in entries})
    rules = get_rules(deck.format)
    validation = validate(entries, cards, rules) if rules else None
    collection = await session.get(Collection, deck.collection_id) if deck.collection_id else None
    owned = {c.card_name: c.quantity for c in collection.cards} if collection else None

    def owned_copies(entry: Entry, card: Card | None) -> int | None:
        if owned is None:
            return None
        if card is not None and card.type_line.startswith(("Basic ", "Basic Snow ")):
            return entry.quantity
        return owned.get(entry.name, 0)

    def card_out(entry: Entry) -> DeckCardOut:
        card: Card | None = cards.get(entry.name)
        return DeckCardOut(
            name=entry.name,
            quantity=entry.quantity,
            board=entry.board,
            mana_cost=card.mana_cost if card else None,
            mana_value=card.mana_value if card else None,
            type_line=card.type_line if card else None,
            scryfall_oracle_id=card.scryfall_oracle_id if card else None,
            produces=land_colors(index.by_name[entry.name]) if entry.name in index.by_name else [],
            owned=owned_copies(entry, card),
        )

    tags = [TagIn.model_validate(t) for t in deck.tags]
    index = await get_card_index(session)
    known = [
        (index.by_name[e.name], e.quantity)
        for e in entries
        if e.board != "side" and e.name in index.by_name
    ]
    archetype: Archetype | None = (
        deck.archetype if deck.archetype in ("aggro", "midrange", "control") else None  # type: ignore[assignment]
    )
    themes = {t.id: t for t in load_themes().themes}
    leaders = [
        index.by_name[e.name] for e in entries if e.board == "commander" and e.name in index.by_name
    ]
    overview = (
        analyze(
            known,
            [Tag(t.kind, t.value) for t in tags],
            themes,
            archetype,
            commander_notes(leaders, known, themes, index.subtype_counts, index.keyword_counts),
        )
        if known
        else None
    )
    game = await session.get(Game, deck.game_id) if deck.game_id else None
    return DeckOut(
        id=deck.id,
        name=deck.name,
        format=deck.format,
        notes=deck.notes,
        created_at=deck.created_at,
        updated_at=deck.updated_at,
        cards=[card_out(e) for e in entries],
        decklist=format_decklist(entries),
        validation=validation,
        tags=tags,
        archetype=archetype,
        overview=overview,
        game_code=game.code if game else None,
        game_name=game.name if game else None,
        collection_id=collection.id if collection else None,
        collection_name=collection.name if collection else None,
        suggest_unowned=deck.suggest_unowned,
    )


async def _editable(session: AsyncSession, deck_id: uuid.UUID, token: str | None) -> Deck:
    deck = await get_deck(session, deck_id)
    if deck is None:
        raise HTTPException(status_code=404, detail={"code": "deck_not_found"})
    if not token_matches(deck, token):
        raise HTTPException(status_code=403, detail={"code": "edit_token_invalid"})
    return deck


async def _check_collection(session: AsyncSession, collection_id: uuid.UUID | None) -> None:
    if collection_id is not None and await session.get(Collection, collection_id) is None:
        raise HTTPException(status_code=404, detail={"code": "collection_not_found"})


@router.post("", status_code=201)
async def create_deck(data: DeckInput, session: Session, request: Request) -> DeckCreated:
    game = player = None
    if data.game_code:
        game = await game_by_code(session, data.game_code)
        if game is None:
            raise HTTPException(status_code=404, detail={"code": "game_not_found"})
        player = current_player(request, game, get_settings().secret_key)
        if player is None:
            raise HTTPException(status_code=403, detail={"code": "not_game_member"})
        touch(game)
    entries = await _entries_from_input(session, data)
    await _check_collection(session, data.collection_id)
    token, token_hash = new_edit_token()
    deck = Deck(
        name=data.name,
        format=data.format,
        notes=data.notes,
        edit_token_hash=token_hash,
        tags=[t.model_dump() for t in data.tags or []],
        archetype=data.archetype,
        game_id=game.id if game else None,
        player_id=player.id if player else None,
        collection_id=data.collection_id,
        suggest_unowned=bool(data.suggest_unowned),
    )
    set_cards(deck, entries)
    session.add(deck)
    await session.commit()
    await session.refresh(deck)
    out = await _deck_out(session, deck)
    return DeckCreated(**out.model_dump(), edit_token=token)


@router.get("")
async def list_decks(
    session: Session, ids: Annotated[list[uuid.UUID], Query(max_length=100)]
) -> list[DeckSummary]:
    """Summaries for the given deck ids (the browser's "My decks" list)."""
    summaries = []
    for deck_id in dict.fromkeys(ids):
        deck = await get_deck(session, deck_id)
        if deck is None:
            continue
        summaries.append(
            DeckSummary(
                id=deck.id,
                name=deck.name,
                format=deck.format,
                updated_at=deck.updated_at,
                main_count=sum(c.quantity for c in deck.cards if c.board == "main"),
                side_count=sum(c.quantity for c in deck.cards if c.board == "side"),
            )
        )
    summaries.sort(key=lambda s: s.updated_at, reverse=True)
    return summaries


@router.get("/{deck_id}")
async def read_deck(deck_id: uuid.UUID, session: Session) -> DeckOut:
    deck = await get_deck(session, deck_id)
    if deck is None:
        raise HTTPException(status_code=404, detail={"code": "deck_not_found"})
    return await _deck_out(session, deck)


@router.get("/{deck_id}/export")
async def export_deck(
    deck_id: uuid.UUID,
    session: Session,
    format: Annotated[str, Query(pattern="^[a-z]{2,12}$")] = "txt",
) -> Response:
    """Download the deck as a file for a game client or deck site."""
    export = FORMATS.get(format)
    if export is None:
        raise HTTPException(status_code=422, detail={"code": "unknown_export_format"})
    deck = await get_deck(session, deck_id)
    if deck is None:
        raise HTTPException(status_code=404, detail={"code": "deck_not_found"})
    entries = entries_of(deck)
    cards = await load_cards(session, {e.name for e in entries})
    export_cards = [
        ExportCard(
            name=e.name,
            quantity=e.quantity,
            board=e.board,
            layout=cards[e.name].layout if e.name in cards else None,
            mana_cost=cards[e.name].mana_cost if e.name in cards else None,
            type_line=cards[e.name].type_line if e.name in cards else None,
        )
        for e in sorted(entries, key=board_order)
    ]
    return Response(
        content=export.render(deck.name, export_cards),
        media_type=f"{export.media_type}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{file_name(deck.name, export)}"'},
    )


@router.put("/{deck_id}")
async def update_deck(
    deck_id: uuid.UUID, data: DeckInput, session: Session, edit_token: EditToken = None
) -> DeckOut:
    deck = await _editable(session, deck_id, edit_token)
    entries = await _entries_from_input(session, data)
    deck.name, deck.format, deck.notes = data.name, data.format, data.notes
    if data.tags is not None:
        deck.tags = [t.model_dump() for t in data.tags]
    if data.archetype is not None:
        deck.archetype = data.archetype
    if "collection_id" in data.model_fields_set:
        await _check_collection(session, data.collection_id)
        deck.collection_id = data.collection_id
    if data.suggest_unowned is not None:
        deck.suggest_unowned = data.suggest_unowned
    set_cards(deck, entries)
    await session.commit()
    await session.refresh(deck)
    return await _deck_out(session, deck)


@router.delete("/{deck_id}", status_code=204)
async def delete_deck(
    deck_id: uuid.UUID, session: Session, edit_token: EditToken = None
) -> Response:
    deck = await _editable(session, deck_id, edit_token)
    await session.delete(deck)
    await session.commit()
    return Response(status_code=204)
