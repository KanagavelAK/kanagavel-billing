"""Item descriptions of more than one line

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "bill_items", "description", type_=sa.String(1000), existing_type=sa.String(100)
    )


def downgrade() -> None:
    op.alter_column(
        "bill_items", "description", type_=sa.String(100), existing_type=sa.String(1000)
    )
