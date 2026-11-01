"""GST-only entries for paper purchase bills

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-01
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "purchase_gst_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fy", sa.Integer(), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("note", sa.String(200), nullable=False),
        sa.Column("scan_path", sa.String(500), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_gst_entries")),
    )
    op.create_index(
        op.f("ix_purchase_gst_entries_entry_date"), "purchase_gst_entries", ["entry_date"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_purchase_gst_entries_entry_date"), table_name="purchase_gst_entries")
    op.drop_table("purchase_gst_entries")
