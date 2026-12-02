"""Game lookups, membership and expiry."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.games.identity import cookie_name, normalize_code, verify
from app.games.models import Game, Player

logger = logging.getLogger(__name__)


async def game_by_code(session: AsyncSession, code: str) -> Game | None:
    normalized = normalize_code(code)
    if not normalized:
        return None
    return await session.scalar(select(Game).where(Game.code == normalized))


def current_player(request: Request, game: Game, secret: str) -> Player | None:
    """The player this browser is in the given game, from its signed cookie."""
    player_id = verify(secret, game.id, request.cookies.get(cookie_name(game.id)))
    if player_id is None:
        return None
    return next((p for p in game.players if p.id == player_id), None)


def touch(game: Game) -> None:
    game.last_active_at = datetime.now(UTC)


async def expire_games(
    sessionmaker: async_sessionmaker[AsyncSession], days: float, now: datetime | None = None
) -> int:
    """Delete games inactive for ``days``; their decks stay and lose the game link."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    async with sessionmaker() as session:
        result = await session.execute(
            delete(Game).where(Game.last_active_at < cutoff).returning(Game.id)
        )
        removed = len(result.all())
        await session.commit()
    if removed:
        logger.info("Removed %d inactive games", removed)
    return removed


def new_player(game: Game, display_name: str, *, host: bool = False) -> Player:
    player = Player(id=uuid.uuid4(), display_name=display_name, is_host=host)
    game.players.append(player)
    return player
