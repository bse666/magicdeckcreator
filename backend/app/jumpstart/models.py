"""Database models for Jumpstart products and their half-deck packs."""

from datetime import date
from typing import Any

from sqlalchemy import Date, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class JumpstartProduct(Base):
    """A Jumpstart release, e.g. JMP (Jumpstart) or J22 (Jumpstart 2022)."""

    __tablename__ = "jumpstart_products"

    code: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    release_date: Mapped[date | None] = mapped_column(Date)


class JumpstartPack(Base):
    """One 20-card Jumpstart pack (half deck) as listed by MTGJSON."""

    __tablename__ = "jumpstart_packs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_name: Mapped[str] = mapped_column(String, unique=True)
    product_code: Mapped[str] = mapped_column(
        ForeignKey("jumpstart_products.code", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String)
    theme: Mapped[str] = mapped_column(String, index=True)
    # [{"name": ..., "count": ...}]
    cards: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    colors: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
