"""Add landlord rent schedules and receivable periods.

Revision ID: v1ah_property_rent_schedules
Revises: v1ag_property_offer_history
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ah_property_rent_schedules"
down_revision = "v1ag_property_offer_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_rent_schedules",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "lease_id",
            sa.String(32),
            sa.ForeignKey("property_leases.id", ondelete="CASCADE"),
            nullable=False,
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
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_due", sa.Float(), nullable=False),
        sa.Column("amount_paid", sa.Float(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("status", sa.String(32), nullable=False, server_default="due"),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reference", sa.String(255), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_rent_schedules_lease_id", "property_rent_schedules", ["lease_id"])
    op.create_index("ix_property_rent_schedules_organization_id", "property_rent_schedules", ["organization_id"])
    op.create_index("ix_property_rent_schedules_landlord_user_id", "property_rent_schedules", ["landlord_user_id"])
    op.create_index("ix_property_rent_schedules_period_start", "property_rent_schedules", ["period_start"])
    op.create_index("ix_property_rent_schedules_due_date", "property_rent_schedules", ["due_date"])
    op.create_index("ix_property_rent_schedules_status", "property_rent_schedules", ["status"])


def downgrade() -> None:
    op.drop_table("property_rent_schedules")
