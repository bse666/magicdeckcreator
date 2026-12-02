"""Add cards and data imports

Revision ID: 0001
Revises:
Create Date: 2026-12-02 19:36:52.012836
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "cards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("ascii_name", sa.String(), nullable=True),
        sa.Column("layout", sa.String(), nullable=False),
        sa.Column("mana_cost", sa.String(), nullable=True),
        sa.Column("mana_value", sa.Float(), nullable=False),
        sa.Column("colors", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("color_identity", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("type_line", sa.String(), nullable=False),
        sa.Column("supertypes", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("types", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("subtypes", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("keywords", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("oracle_text", sa.Text(), nullable=False),
        sa.Column("power", sa.String(), nullable=True),
        sa.Column("toughness", sa.String(), nullable=True),
        sa.Column("loyalty", sa.String(), nullable=True),
        sa.Column("defense", sa.String(), nullable=True),
        sa.Column("legalities", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("printings", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("foreign_names", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("faces", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("scryfall_oracle_id", sa.String(), nullable=True),
        sa.Column("edhrec_rank", sa.Integer(), nullable=True),
        sa.Column("is_funny", sa.Boolean(), nullable=False),
        sa.Column("is_reserved", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_cards_color_identity", "cards", ["color_identity"], unique=False, postgresql_using="gin"
    )
    op.create_index(
        "ix_cards_keywords", "cards", ["keywords"], unique=False, postgresql_using="gin"
    )
    op.create_index(op.f("ix_cards_name"), "cards", ["name"], unique=True)
    op.create_index(
        "ix_cards_name_trgm",
        "cards",
        ["name"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_cards_subtypes", "cards", ["subtypes"], unique=False, postgresql_using="gin"
    )
    op.create_index("ix_cards_types", "cards", ["types"], unique=False, postgresql_using="gin")
    op.create_table(
        "data_imports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("version", sa.String(), nullable=False),
        sa.Column("data_date", sa.String(), nullable=False),
        sa.Column("card_count", sa.Integer(), nullable=False),
        sa.Column(
            "imported_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_data_imports_source"), "data_imports", ["source"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_data_imports_source"), table_name="data_imports")
    op.drop_table("data_imports")
    op.drop_index("ix_cards_types", table_name="cards", postgresql_using="gin")
    op.drop_index("ix_cards_subtypes", table_name="cards", postgresql_using="gin")
    op.drop_index(
        "ix_cards_name_trgm",
        table_name="cards",
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.drop_index(op.f("ix_cards_name"), table_name="cards")
    op.drop_index("ix_cards_keywords", table_name="cards", postgresql_using="gin")
    op.drop_index("ix_cards_color_identity", table_name="cards", postgresql_using="gin")
    op.drop_table("cards")
