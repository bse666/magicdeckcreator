import asyncio

import pytest

from app import scheduler
from app.config import Settings

pytestmark = pytest.mark.anyio


async def test_imports_on_start_then_periodically(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    sleeps: list[float] = []

    async def fake_import(scryfall: bool = False, jumpstart: bool = False) -> None:
        calls.append("import+scryfall" if scryfall else "import")

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) >= 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(scheduler, "_run_card_import", fake_import)
    monkeypatch.setattr(scheduler, "_sleep", fake_sleep)
    with pytest.raises(asyncio.CancelledError):
        await scheduler.card_refresh_loop(Settings(card_import_on_start=True, card_refresh_days=30))
    assert calls == ["import+scryfall", "import+scryfall"]
    assert sleeps == [30 * 86400, 30 * 86400]


async def test_start_only_when_refresh_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    async def fake_import(scryfall: bool = False, jumpstart: bool = False) -> None:
        calls.append("import+scryfall" if scryfall else "import")

    monkeypatch.setattr(scheduler, "_run_card_import", fake_import)
    await scheduler.card_refresh_loop(
        Settings(card_import_on_start=True, card_refresh_days=0, scryfall_import=False)
    )
    assert calls == ["import"]
