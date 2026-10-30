"""purchase bills and payments to suppliers

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-31
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)
MONEY = sa.Numeric(14, 2)


def upgrade() -> None:
    op.create_table(
        "purchase_bills",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fy", sa.Integer(), nullable=False),
        sa.Column("supplier_id", sa.Integer(), nullable=False),
        sa.Column("supplier_name", sa.String(120), nullable=False),
        sa.Column("supplier_gstin", sa.String(15), nullable=False),
        sa.Column("bill_number", sa.String(40), nullable=False),
        sa.Column("bill_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("taxable", MONEY, nullable=False),
        sa.Column("gst_rate", sa.Numeric(5, 2), nullable=False),
        sa.Column("cgst", MONEY, nullable=False),
        sa.Column("sgst", MONEY, nullable=False),
        sa.Column("igst", MONEY, nullable=False),
        sa.Column("other_charges", MONEY, nullable=False),
        sa.Column("total", MONEY, nullable=False),
        sa.Column("notes", sa.String(500), nullable=False),
        sa.Column("scan_path", sa.String(500), nullable=False),
        sa.Column("scan_uploaded_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
            name=op.f("fk_purchase_bills_supplier_id_suppliers"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_bills")),
        sa.UniqueConstraint(
            "supplier_id", "fy", "bill_number", name=op.f("uq_purchase_bills_supplier_id")
        ),
    )
    op.create_index(
        op.f("ix_purchase_bills_supplier_id"), "purchase_bills", ["supplier_id"], unique=False
    )
    op.create_table(
        "purchase_payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("purchase_bill_id", sa.Integer(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("amount", MONEY, nullable=False),
        sa.Column("mode", sa.String(30), nullable=False),
        sa.Column("reference", sa.String(100), nullable=False),
        sa.Column("notes", sa.String(300), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["purchase_bill_id"],
            ["purchase_bills.id"],
            name=op.f("fk_purchase_payments_purchase_bill_id_purchase_bills"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_payments")),
    )
    op.create_index(
        op.f("ix_purchase_payments_purchase_bill_id"),
        "purchase_payments",
        ["purchase_bill_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("purchase_payments")
    op.drop_table("purchase_bills")
