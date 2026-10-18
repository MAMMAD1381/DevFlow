"""add phone and role to user

Revision ID: e4115d40d28e
Revises: 53a4e85cfa1a
Create Date: 2026-10-15 10:36:38.030507

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e4115d40d28e'
down_revision: Union[str, Sequence[str], None] = '53a4e85cfa1a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('role', sa.String(length=10), nullable=False, server_default='user'))
    op.add_column('users', sa.Column('phone', sa.String(length=11), nullable=True))
    with op.batch_alter_table('users') as batch_op:
        batch_op.create_unique_constraint('uq_users_phone', ['phone'])

def downgrade() -> None:
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_constraint('uq_users_phone', type_='unique')
    op.drop_column('users', 'phone')
    op.drop_column('users', 'role')

