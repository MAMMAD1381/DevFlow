"""add refresh tokens and user flags

Revision ID: c1149898b54f
Revises: 53a4e85cfa1a
Create Date: 2026-10-02 09:51:28.032410
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c1149898b54f"
down_revision: str | None = "53a4e85cfa1a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    Note the add/backfill/tighten dance for ``updated_at``: SQLite cannot add
    a NOT NULL column to a table that already has rows, because the row copy
    has no value to put in the new column. So it goes in nullable, gets
    backfilled from ``created_at``, and only then is made NOT NULL.
    """
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
    )
    with op.batch_alter_table("refresh_tokens", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_refresh_tokens_jti"), ["jti"], unique=True)
        batch_op.create_index(
            batch_op.f("ix_refresh_tokens_user_id"), ["user_id"], unique=False
        )

    # Server defaults must render per-backend: Postgres rejects an integer
    # default on a boolean column ("column is_active is of type boolean but
    # default expression is of type integer"), while SQLite accepts the same
    # string. Letting the Boolean type render it keeps this portable.
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_active",
                sa.Boolean(),
                server_default=sa.text("true"),
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(timezone=True)))

    # Backfill existing rows before tightening the NOT NULL constraint.
    op.execute(sa.text("UPDATE users SET updated_at = created_at"))

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column(
            "updated_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )
        # created_at was created as a naive TIMESTAMP (the follow-up migration
        # that was supposed to fix this turned out to be an empty no-op). The
        # model expects a timezone-aware column, so align the schema.
        batch_op.alter_column(
            "created_at",
            existing_type=sa.DateTime(timezone=False),
            type_=sa.DateTime(timezone=True),
            existing_nullable=False,
        )
    # No create_unique_constraint here: the original create-users migration
    # already added uq_users_email and uq_users_username, so re-adding them
    # fails on Postgres with 'relation already exists'. SQLite tolerated the
    # duplicate, which is why this only surfaced once the tests ran there.


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("is_active")

    with op.batch_alter_table("refresh_tokens", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_refresh_tokens_user_id"))
        batch_op.drop_index(batch_op.f("ix_refresh_tokens_jti"))

    op.drop_table("refresh_tokens")
