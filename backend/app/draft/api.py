"""HTTP and WebSocket API for booster drafts inside open games."""

import copy
import random
import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.builder.roles import Function, functions
from app.config import Settings, get_settings
from app.db import get_session, get_sessionmaker
from app.draft import engine
from app.draft.booster import pack_names
from app.draft.live import broadcaster
from app.draft.models import Draft, DraftSet
from app.draft.sets import ensure_set_data, list_sets
from app.games.identity import cookie_name, verify
from app.games.models import Game, Player
from app.games.service import current_player, game_by_code, touch
from app.themes.index import CardIndex, get_card_index

router = APIRouter(tags=["drafts"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]
ROUNDS = 3
MIN_SEATS, MAX_SEATS = 2, 8


class SetOut(BaseModel):
    code: str
    name: str
    set_type: str
    release_date: date | None


class DraftInput(BaseModel):
    set_code: str = Field(min_length=2, max_length=10)
    seats: int = Field(default=8, ge=MIN_SEATS, le=MAX_SEATS)


class PickInput(BaseModel):
    pack_id: int
    card: str = Field(min_length=1, max_length=200)


class SeatOut(BaseModel):
    name: str
    bot: bool
    picks: int
    waiting: int


class DraftCard(BaseModel):
    name: str
    mana_cost: str | None
    mana_value: float
    type_line: str | None
    colors: list[str]
    rarity: str
    # Short hints for the pick: keyword abilities and what the card does.
    keywords: list[str] = []
    roles: list[str] = []


class PackOut(BaseModel):
    id: int
    cards: list[DraftCard]


class DraftOut(BaseModel):
    id: uuid.UUID
    game_code: str
    set_code: str
    set_name: str
    status: str
    is_host: bool
    seat_count: int
    round: int
    rounds: int
    # Cards each player picks in the whole draft (all rounds).
    total_picks: int = 0
    seats: list[SeatOut]
    my_seat: int | None
    pack: PackOut | None
    pool: list[DraftCard]
    version: int


class DraftSummary(BaseModel):
    id: uuid.UUID
    set_code: str
    set_name: str
    status: str
    seat_count: int
    seated: int


MAX_KEYWORDS = 3
HINT_ROLES: frozenset[Function] = frozenset({"removal", "sweeper", "counter", "draw", "ramp"})


def _rarities(draft_set: DraftSet | None) -> dict[str, str]:
    return (
        {str(c["name"]): str(c["rarity"]) for c in (draft_set.cards or {}).values()}
        if (draft_set)
        else {}
    )


def _card(name: str, index: CardIndex, rarities: dict[str, str]) -> DraftCard:
    card = index.by_name.get(name)
    return DraftCard(
        name=name,
        mana_cost=card.mana_cost if card else None,
        mana_value=card.mana_value if card else 0,
        type_line=card.type_line if card else None,
        colors=list(card.color_identity) if card else [],
        rarity=rarities.get(name, "common"),
        keywords=card.keywords[:MAX_KEYWORDS] if card else [],
        roles=sorted(functions(card) & HINT_ROLES) if card else [],
    )


def _lookup(index: CardIndex, rarities: dict[str, str]) -> engine.Lookup:
    def lookup(name: str) -> engine.CardInfo:
        card = index.by_name.get(name)
        return engine.CardInfo(
            colors=tuple(card.color_identity) if card else (),
            rarity=rarities.get(name, "common"),
            basic_land=bool(card and card.type_line.startswith("Basic Land")),
        )

    return lookup


def _seats(draft: Draft) -> list[dict[str, Any]]:
    if draft.status == "lobby":
        return list(draft.state.get("lobby", []))
    return list(draft.state.get("seats", []))


def _my_seat(draft: Draft, player: Player | None) -> int | None:
    if player is None:
        return None
    return next(
        (i for i, s in enumerate(_seats(draft)) if s.get("player_id") == player.id.hex), None
    )


async def _game(session: AsyncSession, game_id: uuid.UUID) -> Game:
    game = await session.get(Game, game_id)
    if game is None:  # pragma: no cover - drafts are deleted with their game
        raise HTTPException(status_code=404, detail={"code": "game_not_found"})
    return game


async def _load(
    session: AsyncSession, draft_id: uuid.UUID, request: Request, settings: Settings, lock: bool
) -> tuple[Draft, Game, Player]:
    query = select(Draft).where(Draft.id == draft_id)
    draft = await session.scalar(query.with_for_update() if lock else query)
    if draft is None:
        raise HTTPException(status_code=404, detail={"code": "draft_not_found"})
    game = await _game(session, draft.game_id)
    player = current_player(request, game, settings.secret_key)
    if player is None:
        raise HTTPException(status_code=403, detail={"code": "not_in_game"})
    return draft, game, player


async def _out(session: AsyncSession, draft: Draft, game: Game, player: Player) -> DraftOut:
    draft_set = await session.get(DraftSet, draft.set_code)
    index = await get_card_index(session)
    rarities = _rarities(draft_set)
    seats = _seats(draft)
    me = _my_seat(draft, player)
    state = draft.state
    pack = None
    pool: list[str] = []
    if draft.status != "lobby" and me is not None:
        current = engine.current_pack(state, me)
        if current is not None:
            pack = PackOut(
                id=current["id"], cards=[_card(n, index, rarities) for n in current["cards"]]
            )
        pool = state["seats"][me]["pool"]
    return DraftOut(
        id=draft.id,
        game_code=game.code,
        set_code=draft.set_code,
        set_name=draft_set.name if draft_set else draft.set_code,
        status=draft.status,
        is_host=player.id == draft.host_id,
        seat_count=draft.seat_count,
        round=min(state.get("round", -1) + 1, ROUNDS) if draft.status != "lobby" else 0,
        rounds=ROUNDS,
        total_picks=sum(len(packs[0]) for packs in state.get("rounds", []) if packs),
        seats=[
            SeatOut(
                name=s["name"],
                bot=bool(s.get("bot")),
                picks=len(s.get("pool", [])),
                waiting=len(state["queues"][i]) if draft.status == "drafting" else 0,
            )
            for i, s in enumerate(seats)
        ],
        my_seat=me,
        pack=pack,
        pool=[_card(n, index, rarities) for n in pool],
        version=draft.version,
    )


async def _commit(session: AsyncSession, draft: Draft, game: Game) -> None:
    flag_modified(draft, "state")
    draft.version += 1
    touch(game)
    await session.commit()
    await session.refresh(draft)
    broadcaster.publish(draft.id, draft.version)


@router.get("/api/drafts/sets")
async def draft_sets(session: Session) -> list[SetOut]:
    return [
        SetOut(code=s.code, name=s.name, set_type=s.set_type, release_date=s.release_date)
        for s in await list_sets(session)
    ]


@router.get("/api/games/{code}/drafts")
async def game_drafts(
    code: str, request: Request, session: Session, settings: AppSettings
) -> list[DraftSummary]:
    game = await game_by_code(session, code)
    if game is None:
        raise HTTPException(status_code=404, detail={"code": "game_not_found"})
    if current_player(request, game, settings.secret_key) is None:
        raise HTTPException(status_code=403, detail={"code": "not_in_game"})
    drafts = await session.scalars(
        select(Draft).where(Draft.game_id == game.id).order_by(Draft.created_at.desc())
    )
    names = {s.code: s.name for s in await list_sets(session)}
    return [
        DraftSummary(
            id=d.id,
            set_code=d.set_code,
            set_name=names.get(d.set_code, d.set_code),
            status=d.status,
            seat_count=d.seat_count,
            seated=sum(1 for s in _seats(d) if not s.get("bot")),
        )
        for d in drafts
    ]


@router.post("/api/games/{code}/drafts", status_code=201)
async def create_draft(
    code: str, data: DraftInput, request: Request, session: Session, settings: AppSettings
) -> DraftOut:
    """Open a draft lobby in a game; its creator takes the first seat and starts it."""
    game = await game_by_code(session, code)
    if game is None:
        raise HTTPException(status_code=404, detail={"code": "game_not_found"})
    player = current_player(request, game, settings.secret_key)
    if player is None:
        raise HTTPException(status_code=403, detail={"code": "not_in_game"})
    if await session.get(DraftSet, data.set_code.upper()) is None:
        raise HTTPException(status_code=422, detail={"code": "unknown_set"})
    draft = Draft(
        game_id=game.id,
        set_code=data.set_code.upper(),
        host_id=player.id,
        seat_count=data.seats,
        status="lobby",
        state={"lobby": [{"name": player.display_name, "player_id": player.id.hex}]},
        version=0,
    )
    session.add(draft)
    await _commit(session, draft, game)
    return await _out(session, draft, game, player)


@router.get("/api/drafts/{draft_id}")
async def read_draft(
    draft_id: uuid.UUID, request: Request, session: Session, settings: AppSettings
) -> DraftOut:
    draft, game, player = await _load(session, draft_id, request, settings, lock=False)
    return await _out(session, draft, game, player)


@router.post("/api/drafts/{draft_id}/seats")
async def take_seat(
    draft_id: uuid.UUID, request: Request, session: Session, settings: AppSettings
) -> DraftOut:
    draft, game, player = await _load(session, draft_id, request, settings, lock=True)
    if draft.status != "lobby":
        raise HTTPException(status_code=409, detail={"code": "draft_started"})
    lobby = list(draft.state.get("lobby", []))
    if _my_seat(draft, player) is None:
        if len(lobby) >= draft.seat_count:
            raise HTTPException(status_code=409, detail={"code": "draft_full"})
        lobby.append({"name": player.display_name, "player_id": player.id.hex})
        draft.state = {"lobby": lobby}
        await _commit(session, draft, game)
    return await _out(session, draft, game, player)


@router.delete("/api/drafts/{draft_id}/seats/me")
async def leave_seat(
    draft_id: uuid.UUID, request: Request, session: Session, settings: AppSettings
) -> DraftOut:
    draft, game, player = await _load(session, draft_id, request, settings, lock=True)
    if draft.status != "lobby":
        raise HTTPException(status_code=409, detail={"code": "draft_started"})
    if player.id == draft.host_id:
        raise HTTPException(status_code=409, detail={"code": "host_cannot_leave"})
    lobby = [s for s in draft.state.get("lobby", []) if s.get("player_id") != player.id.hex]
    draft.state = {"lobby": lobby}
    await _commit(session, draft, game)
    return await _out(session, draft, game, player)


@router.post("/api/drafts/{draft_id}/start")
async def start_draft(
    draft_id: uuid.UUID, request: Request, session: Session, settings: AppSettings
) -> DraftOut:
    """Fill empty seats with bots, open three packs per seat and start picking."""
    draft, game, player = await _load(session, draft_id, request, settings, lock=True)
    if player.id != draft.host_id:
        raise HTTPException(status_code=403, detail={"code": "not_host"})
    if draft.status != "lobby":
        raise HTTPException(status_code=409, detail={"code": "draft_started"})
    try:
        draft_set = await ensure_set_data(session, settings, draft.set_code)
    except Exception as error:
        raise HTTPException(status_code=502, detail={"code": "set_unavailable"}) from error
    if draft_set is None or not draft_set.cards:
        raise HTTPException(status_code=422, detail={"code": "set_unavailable"})
    rng = random.SystemRandom()
    humans = [{**s, "bot": False} for s in draft.state.get("lobby", [])]
    bots = [
        {"name": f"Bot {i + 1}", "player_id": None, "bot": True}
        for i in range(draft.seat_count - len(humans))
    ]
    seats = humans + bots
    rng.shuffle(seats)
    rounds = [
        [pack_names(draft_set.booster, draft_set.cards, rng) for _ in seats] for _ in range(ROUNDS)
    ]
    if not any(rounds[0]):
        raise HTTPException(status_code=422, detail={"code": "set_unavailable"})
    state = engine.new_state(seats, rounds)
    index = await get_card_index(session)
    engine.run_bots(state, _lookup(index, _rarities(draft_set)))
    draft.state = state
    draft.status = "done" if engine.finished(state) else "drafting"
    await _commit(session, draft, game)
    return await _out(session, draft, game, player)


@router.post("/api/drafts/{draft_id}/picks")
async def make_pick(
    draft_id: uuid.UUID,
    data: PickInput,
    request: Request,
    session: Session,
    settings: AppSettings,
) -> DraftOut:
    draft, game, player = await _load(session, draft_id, request, settings, lock=True)
    if draft.status != "drafting":
        raise HTTPException(status_code=409, detail={"code": "not_drafting"})
    seat = _my_seat(draft, player)
    if seat is None:
        raise HTTPException(status_code=403, detail={"code": "not_seated"})
    state = copy.deepcopy(draft.state)
    try:
        engine.pick(state, seat, data.pack_id, data.card)
    except engine.DraftError as error:
        raise HTTPException(status_code=409, detail={"code": error.code}) from error
    draft_set = await session.get(DraftSet, draft.set_code)
    index = await get_card_index(session)
    engine.run_bots(state, _lookup(index, _rarities(draft_set)))
    draft.state = state
    if engine.finished(state):
        draft.status = "done"
    await _commit(session, draft, game)
    return await _out(session, draft, game, player)


@router.websocket("/api/drafts/{draft_id}/live")
async def live(websocket: WebSocket, draft_id: uuid.UUID) -> None:
    """Send the draft's version whenever it changes; clients then reload the draft."""
    settings = get_settings()
    async with get_sessionmaker()() as session:
        draft = await session.get(Draft, draft_id)
        game = await session.get(Game, draft.game_id) if draft else None
    if draft is None or game is None:
        await websocket.close(code=4404)
        return
    if verify(settings.secret_key, game.id, websocket.cookies.get(cookie_name(game.id))) is None:
        await websocket.close(code=4403)
        return
    await websocket.accept()
    queue = broadcaster.subscribe(draft_id)
    try:
        await websocket.send_json({"version": draft.version})
        while True:
            await websocket.send_json({"version": await queue.get()})
    except WebSocketDisconnect:
        pass
    finally:
        broadcaster.unsubscribe(draft_id, queue)
