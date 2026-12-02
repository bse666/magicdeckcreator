"""Database models for card data."""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Card(Base):
    """One gameplay card (all printings share one row), keyed by its full name."""

    __tablename__ = "cards"
    __table_args__ = (
        Index(
            "ix_cards_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        *(
            Index(f"ix_cards_{column}", column, postgresql_using="gin")
            for column in ("color_identity", "types", "subtypes", "keywords")
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True, index=True)
    ascii_name: Mapped[str | None] = mapped_column(String)
    layout: Mapped[str] = mapped_column(String)
    mana_cost: Mapped[str | None] = mapped_column(String)
    mana_value: Mapped[float] = mapped_column(Float, default=0)
    colors: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    color_identity: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    type_line: Mapped[str] = mapped_column(String)
    supertypes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    types: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    subtypes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    keywords: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    oracle_text: Mapped[str] = mapped_column(Text, default="")
    power: Mapped[str | None] = mapped_column(String)
    toughness: Mapped[str | None] = mapped_column(String)
    loyalty: Mapped[str | None] = mapped_column(String)
    defense: Mapped[str | None] = mapped_column(String)
    legalities: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    printings: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    foreign_names: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    faces: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    scryfall_oracle_id: Mapped[str | None] = mapped_column(String)
    edhrec_rank: Mapped[int | None] = mapped_column(Integer)
    is_funny: Mapped[bool] = mapped_column(Boolean, default=False)
    is_reserved: Mapped[bool] = mapped_column(Boolean, default=False)


class DataImport(Base):
    """A finished import of an external data source."""

    __tablename__ = "data_imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String, index=True)
    version: Mapped[str] = mapped_column(String)
    data_date: Mapped[str] = mapped_column(String)
    card_count: Mapped[int] = mapped_column(Integer)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ScryfallCard(Base):
    """Images and prices from Scryfall's oracle card bulk data, keyed by oracle id."""

    __tablename__ = "scryfall_cards"

    oracle_id: Mapped[str] = mapped_column(String, primary_key=True)
    scryfall_uri: Mapped[str | None] = mapped_column(String)
    image_small: Mapped[str | None] = mapped_column(String)
    image_normal: Mapped[str | None] = mapped_column(String)
    image_art_crop: Mapped[str | None] = mapped_column(String)
    back_image_normal: Mapped[str | None] = mapped_column(String)
    price_usd: Mapped[str | None] = mapped_column(String)
    price_eur: Mapped[str | None] = mapped_column(String)
    price_tix: Mapped[str | None] = mapped_column(String)
