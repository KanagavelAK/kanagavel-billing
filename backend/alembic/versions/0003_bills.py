"""sales bills, bill items, bill number series

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
MONEY = sa.Numeric(14, 2)


def upgrade() -> None:
    op.create_table(
        "bills",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fy", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("bill_date", sa.Date(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("company_name", sa.String(120), nullable=False),
        sa.Column("company_address1", sa.String(80), nullable=False),
        sa.Column("company_address2", sa.String(80), nullable=False),
        sa.Column("company_address3", sa.String(80), nullable=False),
        sa.Column("company_state_code", sa.String(2), nullable=False),
        sa.Column("company_gstin", sa.String(15), nullable=False),
        sa.Column("gst_rate", sa.Numeric(5, 2), nullable=False),
        sa.Column("intra_state", sa.Boolean(), nullable=False),
        sa.Column("subtotal", MONEY, nullable=False),
        sa.Column("cgst", MONEY, nullable=False),
        sa.Column("sgst", MONEY, nullable=False),
        sa.Column("igst", MONEY, nullable=False),
        sa.Column("total", MONEY, nullable=False),
        sa.Column("amount_in_words", sa.String(300), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("file_path", sa.String(500), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_bills_company_id_companies"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bills")),
        sa.UniqueConstraint("fy", "number", name=op.f("uq_bills_fy")),
    )
    op.create_index(op.f("ix_bills_company_id"), "bills", ["company_id"], unique=False)
    op.create_table(
        "bill_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bill_id", sa.Integer(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(100), nullable=False),
        sa.Column("hsn_sac", sa.String(20), nullable=False),
        sa.Column("qty", sa.Numeric(12, 3), nullable=True),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("rate", MONEY, nullable=True),
        sa.Column("amount", MONEY, nullable=False),
        sa.ForeignKeyConstraint(
            ["bill_id"],
            ["bills.id"],
            name=op.f("fk_bill_items_bill_id_bills"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bill_items")),
    )
    op.create_index(op.f("ix_bill_items_bill_id"), "bill_items", ["bill_id"], unique=False)
    op.create_table(
        "bill_number_series",
        sa.Column("fy", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("next_number", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("fy", name=op.f("pk_bill_number_series")),
    )


def downgrade() -> None:
    op.drop_table("bill_number_series")
    op.drop_table("bill_items")
    op.drop_table("bills")
