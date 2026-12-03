"""Database models for card collections (the cards a player owns)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Collection(Base):
    """A collection. Anyone with the id can view it; editing needs the secret token."""

    __tablename__ = "collections"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    edit_token_hash: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    cards: Mapped[list[CollectionCard]] = relationship(
        back_populates="collection",
        cascade="all, delete-orphan",
        order_by="CollectionCard.card_name",
        lazy="selectin",
    )


class CollectionCard(Base):
    """How many copies of a card (by name, all printings together) a collection holds."""

    __tablename__ = "collection_cards"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_collection_cards_quantity_positive"),
    )

    collection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True
    )
    card_name: Mapped[str] = mapped_column(String, primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)
    collection: Mapped[Collection] = relationship(back_populates="cards")
