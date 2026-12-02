import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cards.importer import load_file
from app.db import get_session
from app.decks.models import Deck
from app.games.identity import cookie_name, normalize_code, sign, verify
from app.games.models import Game
from app.games.service import expire_games
from app.main import create_app

FIXTURE = Path(__file__).parent / "fixtures" / "AtomicCards.sample.json"


def test_signed_cookie_round_trip_and_tampering() -> None:
    game, player = uuid.uuid4(), uuid.uuid4()
    value = sign("secret", game, player)
    assert verify("secret", game, value) == player
    assert verify("other", game, value) is None
    assert verify("secret", uuid.uuid4(), value) is None
    assert verify("secret", game, f"{uuid.uuid4().hex}.{value.split('.')[1]}") is None
    assert verify("secret", game, "garbage") is None
    assert verify("secret", game, None) is None


def test_normalize_code() -> None:
    assert normalize_code(" abc-def ") == "ABCDEF"
    assert normalize_code("0O1I") == ""


pytestmark = pytest.mark.anyio


@pytest.fixture
async def app_and_db(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[tuple[TestClient, async_sessionmaker[AsyncSession]]]:
    await load_file(sessionmaker, FIXTURE)
    app = create_app()

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    with TestClient(app) as client:
        yield client, sessionmaker


def other_browser(client: TestClient) -> TestClient:
    return TestClient(client.app)


async def test_open_join_and_share_decks(
    app_and_db: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    host, _ = app_and_db
    created = host.post("/api/games", json={"name": " Friday  night ", "display_name": "Sven"})
    assert created.status_code == 201
    game = created.json()
    assert game["name"] == "Friday night"
    assert game["me"]["is_host"] is True
    assert game["decks"] == []
    assert cookie_name(uuid.UUID(game["id"])) in host.cookies

    guest = other_browser(host)
    preview = guest.get(f"/api/games/{game['code'].lower()}").json()
    assert preview["me"] is None
    assert preview["decks"] is None
    assert [p["display_name"] for p in preview["players"]] == ["Sven"]

    taken = guest.post(f"/api/games/{game['code']}/players", json={"display_name": "sven"})
    assert taken.status_code == 409
    assert taken.json()["detail"] == {"code": "name_taken"}
    joined = guest.post(f"/api/games/{game['code']}/players", json={"display_name": "Mia"})
    assert joined.status_code == 201
    assert joined.json()["me"]["display_name"] == "Mia"
    again = guest.post(f"/api/games/{game['code']}/players", json={"display_name": "Other"})
    assert again.status_code == 200
    assert again.json()["me"]["display_name"] == "Mia"

    deck = guest.post(
        "/api/decks",
        json={
            "name": "Burn",
            "format": "modern",
            "decklist": "4 Lightning Bolt",
            "game_code": game["code"],
        },
    )
    assert deck.status_code == 201
    assert deck.json()["game_code"] == game["code"]
    decks = host.get(f"/api/games/{game['code']}").json()["decks"]
    assert [(d["name"], d["player"]) for d in decks] == [("Burn", "Mia")]

    stranger = other_browser(host)
    refused = stranger.post(
        "/api/decks",
        json={
            "name": "X",
            "format": "modern",
            "decklist": "4 Lightning Bolt",
            "game_code": game["code"],
        },
    )
    assert refused.status_code == 403

    assert guest.delete(f"/api/games/{game['code']}/players/me").status_code == 204
    after = host.get(f"/api/games/{game['code']}").json()
    assert [p["display_name"] for p in after["players"]] == ["Sven"]
    assert after["decks"][0]["player"] is None


async def test_unknown_game(
    app_and_db: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = app_and_db
    assert client.get("/api/games/ZZZZZZ").status_code == 404


async def test_expire_inactive_games_keeps_decks(
    app_and_db: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, sessionmaker = app_and_db
    game = client.post("/api/games", json={"name": "Old", "display_name": "Sven"}).json()
    client.post(
        "/api/decks",
        json={
            "name": "Kept",
            "format": "modern",
            "decklist": "4 Lightning Bolt",
            "game_code": game["code"],
        },
    )
    later = datetime.now(UTC) + timedelta(days=31)
    assert await expire_games(sessionmaker, 30, now=datetime.now(UTC)) == 0
    assert await expire_games(sessionmaker, 30, now=later) == 1
    async with sessionmaker() as session:
        assert (await session.scalars(select(Game))).all() == []
        deck = (await session.scalars(select(Deck))).one()
        assert deck.name == "Kept"
        assert deck.game_id is None
