"""FastAPI application entry point."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import get_settings


class Health(BaseModel):
    status: str
    version: str
    llm_enabled: bool


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.app_version)

    @app.get("/api/health")
    async def health() -> Health:
        return Health(
            status="ok",
            version=app.version,
            llm_enabled=settings.anthropic_api_key is not None,
        )

    if settings.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")

    return app


app = create_app()
