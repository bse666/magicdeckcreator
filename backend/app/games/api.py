"""HTTP API for open games: create with a display name, join by code or link."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import get_session
from app.decks.models import Deck
from app.games.identity import cookie_name, new_code, sign
from app.games.models import Game, Player
from app.games.service import current_player, game_by_code, new_player, touch

router = APIRouter(prefix="/api/games", tags=["games"])

Session = Annotated[AsyncSession, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]
MAX_PLAYERS = 16


def _clean(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("must not be blank")
    return cleaned


class JoinInput(BaseModel):
    display_name: str = Field(min_length=1, max_length=40)

    _name = field_validator("display_name")(_clean)


class GameInput(JoinInput):
    name: str = Field(min_length=1, max_length=100)

    _game_name = field_validator("name")(_clean)


class PlayerOut(BaseModel):
    id: uuid.UUID
    display_name: str
    is_host: bool


class GameDeck(BaseModel):
    id: uuid.UUID
    name: str
    format: str
    player: str | None
    updated_at: datetime


class GameOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    created_at: datetime
    players: list[PlayerOut]
    me: PlayerOut | None
    # Only members see the game's decks.
    decks: list[GameDeck] | None


def _player_out(player: Player) -> PlayerOut:
    return PlayerOut(id=player.id, display_name=player.display_name, is_host=player.is_host)


async def _game_out(session: AsyncSession, game: Game, me: Player | None) -> GameOut:
    decks: list[GameDeck] | None = None
    if me is not None:
        names = {p.id: p.display_name for p in game.players}
        rows = await session.scalars(
            select(Deck).where(Deck.game_id == game.id).order_by(Deck.updated_at.desc())
        )
        decks = [
            GameDeck(
                id=d.id,
                name=d.name,
                format=d.format,
                player=names.get(d.player_id) if d.player_id else None,
                updated_at=d.updated_at,
            )
            for d in rows
        ]
    return GameOut(
        id=game.id,
        code=game.code,
        name=game.name,
        created_at=game.created_at,
        players=[_player_out(p) for p in game.players],
        me=_player_out(me) if me else None,
        decks=decks,
    )


def _set_cookie(
    response: Response, request: Request, settings: Settings, game: Game, player: Player
) -> None:
    response.set_cookie(
        cookie_name(game.id),
        sign(settings.secret_key, game.id, player.id),
        max_age=int(settings.game_expiry_days * 86400) or None,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )


async def _require_game(session: AsyncSession, code: str) -> Game:
    game = await game_by_code(session, code)
    if game is None:
        raise HTTPException(status_code=404, detail={"code": "game_not_found"})
    return game


@router.post("", status_code=201)
async def create_game(
    data: GameInput, request: Request, response: Response, session: Session, settings: AppSettings
) -> GameOut:
    """Open a new game; the creator becomes its host."""
    for _ in range(10):
        code = new_code()
        if await game_by_code(session, code) is None:
            break
    else:  # pragma: no cover - 32^6 codes make this practically impossible
        raise HTTPException(status_code=503, detail={"code": "no_free_code"})
    game = Game(code=code, name=data.name, players=[])
    host = new_player(game, data.display_name, host=True)
    session.add(game)
    await session.commit()
    await session.refresh(game)
    _set_cookie(response, request, settings, game, host)
    return await _game_out(session, game, host)


@router.get("/{code}")
async def read_game(
    code: str, request: Request, session: Session, settings: AppSettings
) -> GameOut:
    game = await _require_game(session, code)
    me = current_player(request, game, settings.secret_key)
    if me is not None:
        touch(game)
        await session.commit()
        await session.refresh(game)
    return await _game_out(session, game, me)


@router.post("/{code}/players")
async def join_game(
    code: str,
    data: JoinInput,
    request: Request,
    response: Response,
    session: Session,
    settings: AppSettings,
) -> GameOut:
    """Join a game with a display name (returns the current state if already joined)."""
    game = await _require_game(session, code)
    me = current_player(request, game, settings.secret_key)
    if me is None:
        if len(game.players) >= MAX_PLAYERS:
            raise HTTPException(status_code=409, detail={"code": "game_full"})
        taken = {p.display_name.casefold() for p in game.players}
        if data.display_name.casefold() in taken:
            raise HTTPException(status_code=409, detail={"code": "name_taken"})
        me = new_player(game, data.display_name)
        touch(game)
        try:
            await session.commit()
        except IntegrityError as error:
            await session.rollback()
            raise HTTPException(status_code=409, detail={"code": "name_taken"}) from error
        await session.refresh(game)
        response.status_code = 201
    _set_cookie(response, request, settings, game, me)
    return await _game_out(session, game, me)


@router.delete("/{code}/players/me", status_code=204)
async def leave_game(
    code: str, request: Request, session: Session, settings: AppSettings
) -> Response:
    """Leave a game. Decks stay in the game without a player name."""
    game = await _require_game(session, code)
    me = current_player(request, game, settings.secret_key)
    response = Response(status_code=204)
    response.delete_cookie(cookie_name(game.id))
    if me is not None:
        game.players.remove(me)
        touch(game)
        await session.commit()
    return response
