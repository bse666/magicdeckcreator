"""Add Scryfall images and prices

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-02 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = (
    "scryfall_uri",
    "image_small",
    "image_normal",
    "image_art_crop",
    "back_image_normal",
    "price_usd",
    "price_eur",
    "price_tix",
)


def upgrade() -> None:
    op.create_table(
        "scryfall_cards",
        sa.Column("oracle_id", sa.String(), nullable=False),
        *(sa.Column(name, sa.String(), nullable=True) for name in COLUMNS),
        sa.PrimaryKeyConstraint("oracle_id"),
    )


def downgrade() -> None:
    op.drop_table("scryfall_cards")
