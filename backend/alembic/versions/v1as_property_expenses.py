"""Add auditable property expense records for landlord reports.

Revision ID: v1as_property_expenses
Revises: v1ar_sale_deal_documents
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1as_property_expenses"
down_revision = "v1ar_sale_deal_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_expenses",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "property_id",
            sa.String(32),
            sa.ForeignKey("property_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "lease_id",
            sa.String(32),
            sa.ForeignKey("property_leases.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "organization_id",
            sa.String(32),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "landlord_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(255), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="recorded"),
        sa.Column("void_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in (
        "property_id",
        "lease_id",
        "organization_id",
        "landlord_user_id",
        "created_by_user_id",
        "category",
        "expense_date",
        "status",
    ):
        op.create_index(
            f"ix_property_expenses_{column}",
            "property_expenses",
            [column],
        )
    op.create_table(
        "property_expense_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "expense_id",
            sa.String(32),
            sa.ForeignKey("property_expenses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_property_expense_history_expense_id",
        "property_expense_history",
        ["expense_id"],
    )
    op.create_index(
        "ix_property_expense_history_actor_user_id",
        "property_expense_history",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_property_expense_history_action",
        "property_expense_history",
        ["action"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_property_expense_history_action",
        table_name="property_expense_history",
    )
    op.drop_index(
        "ix_property_expense_history_actor_user_id",
        table_name="property_expense_history",
    )
    op.drop_index(
        "ix_property_expense_history_expense_id",
        table_name="property_expense_history",
    )
    op.drop_table("property_expense_history")
    for column in (
        "status",
        "expense_date",
        "category",
        "created_by_user_id",
        "landlord_user_id",
        "organization_id",
        "lease_id",
        "property_id",
    ):
        op.drop_index(
            f"ix_property_expenses_{column}",
            table_name="property_expenses",
        )
    op.drop_table("property_expenses")
