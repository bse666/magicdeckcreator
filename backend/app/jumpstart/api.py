"""HTTP API for Jumpstart packs: browse, combine, deal and download."""

import random
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.builder.analysis import Overview
from app.db import get_session
from app.decks.exports import FORMATS, ExportCard, file_name
from app.decks.service import load_cards
from app.jumpstart.models import JumpstartPack, JumpstartProduct
from app.jumpstart.service import deal, describe, merged_cards
from app.themes.api import TagIn
from app.themes.catalog import load_themes
from app.themes.index import get_card_index

router = APIRouter(prefix="/api/jumpstart", tags=["jumpstart"])

Session = Annotated[AsyncSession, Depends(get_session)]
MAX_COMBINED = 3


class ProductOut(BaseModel):
    code: str
    name: str
    release_date: date | None
    pack_count: int
    theme_count: int


class PackOut(BaseModel):
    id: int
    name: str
    theme: str
    product_code: str
    colors: list[str]
    card_count: int


class PackCard(BaseModel):
    name: str
    quantity: int
    mana_cost: str | None
    type_line: str | None


class CombinedOut(BaseModel):
    name: str
    packs: list[PackOut]
    cards: list[PackCard]
    tags: list[TagIn]
    overview: Overview


class DealRequest(BaseModel):
    players: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        min_length=1, max_length=16
    )
    products: list[str] | None = Field(default=None, max_length=20)
    packs_per_player: int = Field(default=2, ge=1, le=MAX_COMBINED)


class DealtHand(BaseModel):
    player: str
    packs: list[PackOut]


def _pack_out(pack: JumpstartPack) -> PackOut:
    return PackOut(
        id=pack.id,
        name=pack.name,
        theme=pack.theme,
        product_code=pack.product_code,
        colors=list(pack.colors),
        card_count=sum(int(c["count"]) for c in pack.cards),
    )


async def _packs_by_id(session: AsyncSession, ids: list[int]) -> list[JumpstartPack]:
    if not 1 <= len(ids) <= MAX_COMBINED:
        raise HTTPException(status_code=422, detail={"code": "pack_count"})
    rows = await session.scalars(select(JumpstartPack).where(JumpstartPack.id.in_(ids)))
    found = {p.id: p for p in rows}
    if any(i not in found for i in ids):
        raise HTTPException(status_code=404, detail={"code": "pack_not_found"})
    return [found[i] for i in ids]


PackIds = Annotated[list[int], Query(alias="packs", min_length=1, max_length=MAX_COMBINED)]


def _combined_name(packs: list[JumpstartPack]) -> str:
    return " + ".join(p.name for p in packs)


@router.get("/products")
async def list_products(session: Session) -> list[ProductOut]:
    rows = await session.execute(
        select(
            JumpstartProduct,
            func.count(JumpstartPack.id),
            func.count(func.distinct(JumpstartPack.theme)),
        )
        .join(JumpstartPack, JumpstartPack.product_code == JumpstartProduct.code)
        .group_by(JumpstartProduct.code)
        .order_by(JumpstartProduct.release_date.desc().nulls_last(), JumpstartProduct.code)
    )
    return [
        ProductOut(
            code=product.code,
            name=product.name,
            release_date=product.release_date,
            pack_count=packs,
            theme_count=themes,
        )
        for product, packs, themes in rows.all()
    ]


@router.get("/packs")
async def list_packs(
    session: Session,
    product: Annotated[str | None, Query(max_length=10)] = None,
) -> list[PackOut]:
    query = select(JumpstartPack).order_by(JumpstartPack.theme, JumpstartPack.name)
    if product:
        query = query.where(JumpstartPack.product_code == product)
    return [_pack_out(p) for p in await session.scalars(query)]


@router.get("/combined")
async def combined(session: Session, ids: PackIds) -> CombinedOut:
    """One or more packs shuffled together, with a description of how they play."""
    packs = await _packs_by_id(session, ids)
    index = await get_card_index(session)
    themes = {t.id: t for t in load_themes().themes}
    described = describe(packs, index, themes)
    return CombinedOut(
        name=_combined_name(packs),
        packs=[_pack_out(p) for p in packs],
        cards=[
            PackCard(
                name=name,
                quantity=count,
                mana_cost=index.by_name[name].mana_cost if name in index.by_name else None,
                type_line=index.by_name[name].type_line if name in index.by_name else None,
            )
            for name, count in described.cards
        ],
        tags=[TagIn(kind=t.kind, value=t.value) for t in described.tags],
        overview=described.overview,
    )


@router.post("/deal")
async def deal_packs(session: Session, request: DealRequest) -> list[DealtHand]:
    """Deal random packs to each player."""
    query = select(JumpstartPack)
    if request.products:
        query = query.where(JumpstartPack.product_code.in_(request.products))
    packs = list(await session.scalars(query))
    if not packs:
        raise HTTPException(status_code=422, detail={"code": "no_packs"})
    hands = deal(packs, len(request.players), request.packs_per_player, random.SystemRandom())
    return [
        DealtHand(player=player, packs=[_pack_out(p) for p in hand])
        for player, hand in zip(request.players, hands, strict=True)
    ]


@router.get("/export")
async def export_packs(
    session: Session,
    ids: PackIds,
    format: Annotated[str, Query(pattern="^[a-z]{2,12}$")] = "txt",
) -> Response:
    """Download packs shuffled together as one deck file."""
    export = FORMATS.get(format)
    if export is None:
        raise HTTPException(status_code=422, detail={"code": "unknown_export_format"})
    packs = await _packs_by_id(session, ids)
    name = _combined_name(packs)
    merged = merged_cards(packs)
    cards = await load_cards(session, {n for n, _ in merged})
    export_cards = [
        ExportCard(
            name=n,
            quantity=q,
            board="main",
            layout=cards[n].layout if n in cards else None,
            mana_cost=cards[n].mana_cost if n in cards else None,
            type_line=cards[n].type_line if n in cards else None,
        )
        for n, q in merged
    ]
    return Response(
        content=export.render(name, export_cards),
        media_type=f"{export.media_type}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{file_name(name, export)}"'},
    )
