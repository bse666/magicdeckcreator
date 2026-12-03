"""Link previews for shared decks.

Chat apps and social networks read Open Graph tags from the HTML of a link
without running JavaScript. ``/decks/<id>`` therefore gets the single-page
app's ``index.html`` with the deck's name, a short description and a card
image filled into its ``<head>``.
"""

import html
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cards.models import Card, ScryfallCard
from app.db import get_session
from app.decks.models import Deck

Session = Annotated[AsyncSession, Depends(get_session)]
FORMAT_NAMES = {"limited": "Limited", "commander": "Commander"}
MAX_NAMES = 5


def _meta(properties: dict[str, str]) -> str:
    tags = []
    for key, value in properties.items():
        attribute = "name" if key.startswith("twitter:") or key == "description" else "property"
        tags.append(f'<meta {attribute}="{key}" content="{html.escape(value)}" />')
    return "\n    ".join(tags)


def inject(page: str, title: str, properties: dict[str, str]) -> str:
    """Set the page title and add meta tags to the head of the app's index.html."""
    new_title = f"<title>{html.escape(title)}</title>"
    page = page.replace("<title>MagicDeckCreator</title>", new_title, 1)
    return page.replace("</head>", f"  {_meta(properties)}\n  </head>", 1)


async def _image(session: AsyncSession, request: Request, names: list[str]) -> str | None:
    if not names:
        return None
    rows = await session.execute(
        select(Card.name, ScryfallCard.oracle_id, ScryfallCard.image_normal)
        .join(ScryfallCard, ScryfallCard.oracle_id == Card.scryfall_oracle_id)
        .where(Card.name.in_(names), ScryfallCard.image_normal.is_not(None))
    )
    found = {name: (oracle_id, url) for name, oracle_id, url in rows}
    for name in names:
        if name in found:
            oracle_id, url = found[name]
            if getattr(request.app.state, "image_cache", None) is not None:
                return str(request.url_for("card_image", oracle_id=oracle_id, kind="normal"))
            return str(url)
    return None


def preview_router(index_html: Path) -> APIRouter:
    router = APIRouter(include_in_schema=False)

    @router.get("/decks/{deck_id}", response_class=HTMLResponse)
    async def deck_page(deck_id: str, request: Request, session: Session) -> HTMLResponse:
        page = index_html.read_text(encoding="utf-8")
        try:
            key = uuid.UUID(deck_id)
        except ValueError:  # e.g. /decks/new
            return HTMLResponse(page)
        deck = await session.get(Deck, key)
        if deck is None:
            return HTMLResponse(page)
        board = {c.card_name: c for c in deck.cards}
        commanders = [c.card_name for c in deck.cards if c.board == "commander"]
        main = sorted(
            (c for c in deck.cards if c.board == "main"), key=lambda c: (-c.quantity, c.card_name)
        )
        types = {
            name: type_line
            for name, type_line in await session.execute(
                select(Card.name, Card.type_line).where(Card.name.in_(list(board)))
            )
        }
        spells = [c.card_name for c in main if "Land" not in types.get(c.card_name, "Land")]
        count = sum(c.quantity for c in deck.cards if c.board != "side")
        format_name = FORMAT_NAMES.get(deck.format, deck.format.capitalize())
        shown = (commanders + spells)[:MAX_NAMES]
        description = f"{format_name} deck, {count} cards"
        if shown:
            description += ": " + ", ".join(shown) + (" …" if len(spells) > MAX_NAMES else "")
        properties = {
            "description": description,
            "og:type": "website",
            "og:site_name": "MagicDeckCreator",
            "og:title": deck.name,
            "og:description": description,
            "og:url": str(request.url),
        }
        image = await _image(session, request, commanders + spells)
        if image:
            properties["og:image"] = image
            properties["twitter:card"] = "summary_large_image"
        else:
            properties["twitter:card"] = "summary"
        return HTMLResponse(inject(page, f"{deck.name} · MagicDeckCreator", properties))

    return router
