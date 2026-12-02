"""Add decks

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02 20:03:03.733598
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "decks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("edit_token_hash", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("format", sa.String(length=40), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "deck_cards",
        sa.Column("deck_id", sa.UUID(), nullable=False),
        sa.Column("card_name", sa.String(), nullable=False),
        sa.Column("board", sa.String(length=10), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("board IN ('main', 'side')", name="ck_deck_cards_board"),
        sa.CheckConstraint("quantity > 0", name="ck_deck_cards_quantity_positive"),
        sa.ForeignKeyConstraint(["deck_id"], ["decks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("deck_id", "card_name", "board"),
    )


def downgrade() -> None:
    op.drop_table("deck_cards")
    op.drop_table("decks")
