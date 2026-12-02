"""Add open games and players

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-02 21:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "games",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=8), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_active_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_games_code", "games", ["code"], unique=True)
    op.create_index("ix_games_last_active_at", "games", ["last_active_at"])
    op.create_table(
        "players",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("game_id", sa.UUID(), nullable=False),
        sa.Column("display_name", sa.String(length=40), nullable=False),
        sa.Column("is_host", sa.Boolean(), nullable=False),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["game_id"], ["games.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("game_id", "display_name", name="uq_players_game_name"),
    )
    op.create_index("ix_players_game_id", "players", ["game_id"])
    op.add_column("decks", sa.Column("game_id", sa.UUID(), nullable=True))
    op.add_column("decks", sa.Column("player_id", sa.UUID(), nullable=True))
    op.create_index("ix_decks_game_id", "decks", ["game_id"])
    op.create_foreign_key(
        "fk_decks_game_id", "decks", "games", ["game_id"], ["id"], ondelete="SET NULL"
    )
    op.create_foreign_key(
        "fk_decks_player_id", "decks", "players", ["player_id"], ["id"], ondelete="SET NULL"
    )


def downgrade() -> None:
    op.drop_constraint("fk_decks_player_id", "decks", type_="foreignkey")
    op.drop_constraint("fk_decks_game_id", "decks", type_="foreignkey")
    op.drop_index("ix_decks_game_id", table_name="decks")
    op.drop_column("decks", "player_id")
    op.drop_column("decks", "game_id")
    op.drop_index("ix_players_game_id", table_name="players")
    op.drop_table("players")
    op.drop_index("ix_games_last_active_at", table_name="games")
    op.drop_index("ix_games_code", table_name="games")
    op.drop_table("games")
