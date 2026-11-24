"""add unique constraint on words user_id and word

Revision ID: d4a9e1c2b3f0
Revises: cb2d84a5bfa6
Create Date: 2026-11-24 12:26:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4a9e1c2b3f0"
down_revision: str | Sequence[str] | None = "cb2d84a5bfa6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_unique_constraint(
        "uq_words_user_id_word", "words", ["user_id", "word"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("uq_words_user_id_word", "words", type_="unique")