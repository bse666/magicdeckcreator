"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.cards.api import router as cards_router
from app.config import get_settings
from app.formats.api import router as formats_router
from app.scheduler import background_jobs


class Health(BaseModel):
    status: str
    version: str
    llm_enabled: bool


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with background_jobs(settings):
            yield

    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)

    @app.get("/api/health")
    async def health() -> Health:
        return Health(
            status="ok",
            version=app.version,
            llm_enabled=settings.anthropic_api_key is not None,
        )

    app.include_router(cards_router)
    app.include_router(formats_router)

    if settings.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")

    return app


app = create_app()
