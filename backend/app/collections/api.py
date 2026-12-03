"""HTTP API for card collections: import, view, update and delete."""

import hmac
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.collections.models import Collection, CollectionCard
from app.collections.parse import MAX_QUANTITY, CollectionFormatError, parse_collection
from app.db import get_session
from app.decks.decklist import Entry
from app.decks.service import hash_token, new_edit_token, resolve_entries

router = APIRouter(prefix="/api/collections", tags=["collections"])

Session = Annotated[AsyncSession, Depends(get_session)]
EditToken = Annotated[str | None, Header(alias="X-Edit-Token")]
MAX_TEXT = 3_000_000
MAX_UNKNOWN = 100
RESOLVE_BATCH = 2000


class CollectionInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    # A CSV export of a collection app or a plain card list.
    text: str = Field(default="", max_length=MAX_TEXT)


class CollectionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    text: str | None = Field(default=None, max_length=MAX_TEXT)
    # replace: the text is the whole collection; add: its cards are added.
    mode: Literal["replace", "add"] = "replace"


class OwnedCard(BaseModel):
    name: str
    quantity: int


class CollectionSummary(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime
    card_count: int
    unique_count: int


class CollectionOut(CollectionSummary):
    cards: list[OwnedCard]
    # Names from the last import that are not in the card database.
    unknown: list[str] = []


class CollectionCreated(CollectionOut):
    edit_token: str


def _out(collection: Collection, unknown: list[str] | None = None) -> CollectionOut:
    return CollectionOut(
        id=collection.id,
        name=collection.name,
        created_at=collection.created_at,
        updated_at=collection.updated_at,
        card_count=sum(c.quantity for c in collection.cards),
        unique_count=len(collection.cards),
        cards=[OwnedCard(name=c.card_name, quantity=c.quantity) for c in collection.cards],
        unknown=(unknown or [])[:MAX_UNKNOWN],
    )


async def _read(session: AsyncSession, text: str) -> tuple[dict[str, int], list[str]]:
    try:
        counts = parse_collection(text)
    except CollectionFormatError as error:
        raise HTTPException(
            status_code=422,
            detail={"code": "collection_line", "line": error.line_number, "text": error.line},
        ) from error
    entries = [Entry(name[:200], quantity, "main") for name, quantity in counts.items()]
    owned: dict[str, int] = {}
    unknown: list[str] = []
    # Resolve in batches to stay below the database's query parameter limit.
    for start in range(0, len(entries), RESOLVE_BATCH):
        resolved = await resolve_entries(session, entries[start : start + RESOLVE_BATCH])
        unknown.extend(resolved.unknown)
        for entry in resolved.entries:
            owned[entry.name] = min(owned.get(entry.name, 0) + entry.quantity, MAX_QUANTITY)
    return owned, unknown


def _set_cards(collection: Collection, owned: dict[str, int]) -> None:
    collection.cards = [
        CollectionCard(card_name=name, quantity=quantity)
        for name, quantity in sorted(owned.items())
        if quantity > 0
    ]


async def get_collection(session: AsyncSession, collection_id: uuid.UUID) -> Collection | None:
    return await session.get(Collection, collection_id)


async def owned_cards(session: AsyncSession, collection_id: uuid.UUID) -> dict[str, int]:
    """Card names and copies owned, for building decks from a collection."""
    collection = await get_collection(session, collection_id)
    if collection is None:
        raise HTTPException(status_code=404, detail={"code": "collection_not_found"})
    return {c.card_name: c.quantity for c in collection.cards}


async def _editable(
    session: AsyncSession, collection_id: uuid.UUID, token: str | None
) -> Collection:
    collection = await get_collection(session, collection_id)
    if collection is None:
        raise HTTPException(status_code=404, detail={"code": "collection_not_found"})
    if token is None or not hmac.compare_digest(collection.edit_token_hash, hash_token(token)):
        raise HTTPException(status_code=403, detail={"code": "edit_token_invalid"})
    return collection


@router.post("", status_code=201)
async def create_collection(data: CollectionInput, session: Session) -> CollectionCreated:
    """Import a collection; the response holds the secret edit token (shown only once)."""
    owned, unknown = await _read(session, data.text)
    token, token_hash = new_edit_token()
    collection = Collection(name=data.name, edit_token_hash=token_hash, cards=[])
    _set_cards(collection, owned)
    session.add(collection)
    await session.commit()
    await session.refresh(collection)
    return CollectionCreated(**_out(collection, unknown).model_dump(), edit_token=token)


@router.get("")
async def list_collections(
    session: Session, ids: Annotated[list[uuid.UUID], Query(max_length=50)]
) -> list[CollectionSummary]:
    """Summaries for the given collection ids (the browser's own collections)."""
    found = []
    for collection_id in dict.fromkeys(ids):
        collection = await get_collection(session, collection_id)
        if collection is not None:
            found.append(
                CollectionSummary(**_out(collection).model_dump(exclude={"cards", "unknown"}))
            )
    found.sort(key=lambda c: c.updated_at, reverse=True)
    return found


@router.get("/{collection_id}")
async def read_collection(collection_id: uuid.UUID, session: Session) -> CollectionOut:
    collection = await get_collection(session, collection_id)
    if collection is None:
        raise HTTPException(status_code=404, detail={"code": "collection_not_found"})
    return _out(collection)


@router.put("/{collection_id}")
async def update_collection(
    collection_id: uuid.UUID, data: CollectionUpdate, session: Session, token: EditToken = None
) -> CollectionOut:
    collection = await _editable(session, collection_id, token)
    unknown: list[str] = []
    if data.name is not None:
        collection.name = data.name
    if data.text is not None:
        owned, unknown = await _read(session, data.text)
        if data.mode == "add":
            for card in collection.cards:
                owned[card.card_name] = min(
                    owned.get(card.card_name, 0) + card.quantity, MAX_QUANTITY
                )
        _set_cards(collection, owned)
    await session.commit()
    await session.refresh(collection)
    return _out(collection, unknown)


@router.delete("/{collection_id}", status_code=204)
async def delete_collection(
    collection_id: uuid.UUID, session: Session, token: EditToken = None
) -> Response:
    collection = await _editable(session, collection_id, token)
    await session.delete(collection)
    await session.commit()
    return Response(status_code=204)
