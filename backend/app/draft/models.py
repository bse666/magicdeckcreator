"""Database models for booster drafts."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class DraftSet(Base):
    """A set that can be drafted; booster data is loaded from MTGJSON on first use."""

    __tablename__ = "draft_sets"

    code: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    set_type: Mapped[str] = mapped_column(String)
    release_date: Mapped[date | None] = mapped_column(Date)
    # MTGJSON booster definition ("draft" or "play" booster) and {uuid: {name, rarity}}.
    booster: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    cards: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class Draft(Base):
    """A booster draft inside an open game; its whole state is one JSON document."""

    __tablename__ = "drafts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    game_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("games.id", ondelete="CASCADE"), index=True
    )
    set_code: Mapped[str] = mapped_column(String)
    host_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    seat_count: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String, default="lobby")
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
