"""Allow the commander board for deck cards

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03 07:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_deck_cards_board", "deck_cards", type_="check")
    op.create_check_constraint(
        "ck_deck_cards_board", "deck_cards", "board IN ('main', 'side', 'commander')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM deck_cards WHERE board = 'commander'")
    op.drop_constraint("ck_deck_cards_board", "deck_cards", type_="check")
    op.create_check_constraint("ck_deck_cards_board", "deck_cards", "board IN ('main', 'side')")
