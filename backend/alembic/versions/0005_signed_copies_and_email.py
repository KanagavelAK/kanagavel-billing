"""signed copies, bill email log, email settings

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column(
        "bills", sa.Column("signed_copy_path", sa.String(500), nullable=False, server_default="")
    )
    op.alter_column("bills", "signed_copy_path", server_default=None)
    op.add_column("bills", sa.Column("signed_copy_uploaded_at", TS, nullable=True))
    op.create_table(
        "bill_emails",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bill_id", sa.Integer(), nullable=False),
        sa.Column("sent_at", TS, nullable=False),
        sa.Column("to", sa.String(300), nullable=False),
        sa.Column("cc", sa.String(300), nullable=False),
        sa.Column("subject", sa.String(300), nullable=False),
        sa.Column("attachments", sa.String(500), nullable=False),
        sa.ForeignKeyConstraint(
            ["bill_id"],
            ["bills.id"],
            name=op.f("fk_bill_emails_bill_id_bills"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bill_emails")),
    )
    op.create_index(op.f("ix_bill_emails_bill_id"), "bill_emails", ["bill_id"], unique=False)
    op.create_table(
        "email_settings",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("gmail_address", sa.String(200), nullable=False),
        sa.Column("app_password", sa.String(100), nullable=False),
        sa.Column("from_name", sa.String(200), nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_email_settings_single_row")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_settings")),
    )


def downgrade() -> None:
    op.drop_table("email_settings")
    op.drop_table("bill_emails")
    op.drop_column("bills", "signed_copy_uploaded_at")
    op.drop_column("bills", "signed_copy_path")
