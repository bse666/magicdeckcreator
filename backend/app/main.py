"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.types import Scope

from app.builder.api import router as builder_router
from app.cards.api import router as cards_router
from app.config import get_settings
from app.db import get_sessionmaker
from app.decks.api import router as decks_router
from app.draft.api import router as draft_router
from app.formats.api import router as formats_router
from app.games.api import router as games_router
from app.jumpstart.api import router as jumpstart_router
from app.llm.api import router as assistant_router
from app.mcp_server.server import TokenGate, create_mcp_server, mcp_asgi
from app.scheduler import background_jobs
from app.themes.api import router as themes_router


class SinglePageApp(StaticFiles):
    """Serve the built frontend; unknown non-API paths get index.html for client routing."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code != 404 or path.startswith("api/"):
                raise
            return await super().get_response("index.html", scope)


class Health(BaseModel):
    status: str
    version: str
    llm_enabled: bool
    mcp_enabled: bool


def create_app() -> FastAPI:
    settings = get_settings()
    mcp = create_mcp_server(get_sessionmaker) if settings.mcp_token else None

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with background_jobs(settings):
            if mcp is None:
                yield
            else:
                async with mcp.session_manager.run():
                    yield

    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)

    @app.get("/api/health")
    async def health() -> Health:
        return Health(
            status="ok",
            version=app.version,
            llm_enabled=bool(settings.anthropic_api_key),
            mcp_enabled=mcp is not None,
        )

    app.include_router(cards_router)
    app.include_router(formats_router)
    app.include_router(decks_router)
    app.include_router(themes_router)
    app.include_router(builder_router)
    app.include_router(games_router)
    app.include_router(jumpstart_router)
    app.include_router(draft_router)
    app.include_router(assistant_router)

    if mcp is not None and settings.mcp_token:
        app.add_middleware(TokenGate, mcp_app=mcp_asgi(mcp), token=settings.mcp_token)

    if settings.static_dir.is_dir():
        app.mount("/", SinglePageApp(directory=settings.static_dir, html=True), name="frontend")

    return app


app = create_app()
