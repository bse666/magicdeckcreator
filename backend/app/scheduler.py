"""Periodic background jobs.

The card import runs in a subprocess so its memory and CPU use never block
the web server's event loop.
"""

import asyncio
import contextlib
import logging
import sys
from collections.abc import AsyncIterator

from app.config import Settings

logger = logging.getLogger(__name__)

_sleep = asyncio.sleep  # indirection so tests can skip the wait


async def _run_cli(command: str) -> None:
    process = await asyncio.create_subprocess_exec(sys.executable, "-m", "app.cli", command)
    code = await process.wait()
    if code != 0:
        logger.error("%s exited with code %d", command, code)


async def _run_card_import(scryfall: bool = False, jumpstart: bool = False) -> None:
    await _run_cli("import-cards")
    if scryfall:
        await _run_cli("import-scryfall")
    if jumpstart:
        await _run_cli("import-jumpstart")
    await _run_cli("import-sets")


async def _safe_card_import(settings: Settings | None = None) -> None:
    try:
        await _run_card_import(
            scryfall=settings is not None and settings.scryfall_import,
            jumpstart=settings is not None and settings.jumpstart_import,
        )
    except Exception:
        logger.exception("Card import failed")


async def card_refresh_loop(settings: Settings) -> None:
    if settings.card_import_on_start:
        await _safe_card_import(settings)
    if settings.card_refresh_days <= 0:
        return
    interval = settings.card_refresh_days * 86400
    while True:
        await _sleep(interval)
        await _safe_card_import(settings)


GAME_CLEANUP_INTERVAL = 6 * 3600


async def game_cleanup_loop(settings: Settings) -> None:
    from app.db import get_sessionmaker
    from app.games.service import expire_games

    while True:
        try:
            await expire_games(get_sessionmaker(), settings.game_expiry_days)
        except Exception:
            logger.exception("Game cleanup failed")
        await _sleep(GAME_CLEANUP_INTERVAL)


@contextlib.asynccontextmanager
async def background_jobs(settings: Settings) -> AsyncIterator[None]:
    tasks = []
    if settings.card_import_on_start or settings.card_refresh_days > 0:
        tasks.append(asyncio.create_task(card_refresh_loop(settings)))
    if settings.game_expiry_days > 0:
        tasks.append(asyncio.create_task(game_cleanup_loop(settings)))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
