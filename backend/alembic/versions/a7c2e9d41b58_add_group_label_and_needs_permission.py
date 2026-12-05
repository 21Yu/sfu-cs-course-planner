"""add group_label and needs_permission

Revision ID: a7c2e9d41b58
Revises: 5f0013aa4ec8
Create Date: 2026-12-02 15:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7c2e9d41b58'
down_revision: Union[str, Sequence[str], None] = '5f0013aa4ec8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'program_requirement_courses',
        sa.Column('group_label', sa.String(length=100), nullable=True),
    )
    op.add_column(
        'program_requirement_courses',
        sa.Column('needs_permission', sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('program_requirement_courses', 'needs_permission')
    op.drop_column('program_requirement_courses', 'group_label')
