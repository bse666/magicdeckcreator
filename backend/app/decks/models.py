"""Database models for saved decks."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Deck(Base):
    """A saved deck. Anyone with the id can view it; editing needs the secret token."""

    __tablename__ = "decks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    edit_token_hash: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    format: Mapped[str] = mapped_column(String(40))
    notes: Mapped[str] = mapped_column(Text, default="")
    # Tags ({"kind", "value"}) and archetype the deck was built for; used for the overview.
    tags: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    archetype: Mapped[str | None] = mapped_column(String(20))
    # Set when the deck was created inside an open game.
    game_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("games.id", ondelete="SET NULL"), index=True
    )
    player_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("players.id", ondelete="SET NULL")
    )
    # The collection the deck is built from: owned cards come first when editing.
    collection_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("collections.id", ondelete="SET NULL")
    )
    # With a collection: suggest cards it lacks too (marked as missing).
    suggest_unowned: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    cards: Mapped[list[DeckCard]] = relationship(
        back_populates="deck",
        cascade="all, delete-orphan",
        order_by="(DeckCard.board, DeckCard.card_name)",
        lazy="selectin",
    )


class DeckCard(Base):
    """A card entry in a deck. Stored by name so card data refreshes never break decks."""

    __tablename__ = "deck_cards"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_deck_cards_quantity_positive"),
        CheckConstraint("board IN ('main', 'side', 'commander')", name="ck_deck_cards_board"),
    )

    deck_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True
    )
    card_name: Mapped[str] = mapped_column(String, primary_key=True)
    board: Mapped[str] = mapped_column(String(10), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)
    deck: Mapped[Deck] = relationship(back_populates="cards")
