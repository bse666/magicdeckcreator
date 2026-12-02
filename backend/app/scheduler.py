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


async def _run_card_import() -> None:
    process = await asyncio.create_subprocess_exec(sys.executable, "-m", "app.cli", "import-cards")
    code = await process.wait()
    if code != 0:
        logger.error("Card import exited with code %d", code)


async def card_refresh_loop(settings: Settings) -> None:
    interval = settings.card_refresh_hours * 3600
    while True:
        try:
            await _run_card_import()
        except Exception:
            logger.exception("Card import failed")
        await asyncio.sleep(interval)


@contextlib.asynccontextmanager
async def background_jobs(settings: Settings) -> AsyncIterator[None]:
    task = None
    if settings.card_refresh_hours > 0:
        task = asyncio.create_task(card_refresh_loop(settings))
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
