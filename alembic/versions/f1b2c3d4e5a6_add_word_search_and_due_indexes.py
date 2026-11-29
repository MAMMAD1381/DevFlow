"""add word search trigram and due-words composite indexes

Revision ID: f1b2c3d4e5a6
Revises: d4a9e1c2b3f0
Create Date: 2026-11-27 11:10:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f1b2c3d4e5a6"
down_revision: str | Sequence[str] | None = "d4a9e1c2b3f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_index(
        "ix_words_user_id_next_review_at",
        "words",
        ["user_id", "next_review_at"],
        unique=False,
    )
    op.create_index(
        "ix_words_word_trgm",
        "words",
        ["word"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"word": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_words_meaning_trgm",
        "words",
        ["meaning"],
        unique=False,
        postgresql_using="gin",
        postgresql_ops={"meaning": "gin_trgm_ops"},
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_words_meaning_trgm", table_name="words")
    op.drop_index("ix_words_word_trgm", table_name="words")
    op.drop_index("ix_words_user_id_next_review_at", table_name="words")
