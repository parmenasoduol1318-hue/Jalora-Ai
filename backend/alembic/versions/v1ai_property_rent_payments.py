"""Add append-only rental payment allocation and audit records.

Revision ID: v1ai_property_rent_payments
Revises: v1ah_property_rent_schedules
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ai_property_rent_payments"
down_revision = "v1ah_property_rent_schedules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_rent_payments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "schedule_id",
            sa.String(32),
            sa.ForeignKey("property_rent_schedules.id", ondelete="CASCADE"),
            nullable=False,
        ),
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
        sa.Column(
            "created_by_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "original_payment_id",
            sa.String(32),
            sa.ForeignKey("property_rent_payments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("payment_kind", sa.String(32), nullable=False, server_default="manual_recorded"),
        sa.Column("status", sa.String(32), nullable=False, server_default="recorded"),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(255), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_rent_payments_schedule_id", "property_rent_payments", ["schedule_id"])
    op.create_index("ix_property_rent_payments_lease_id", "property_rent_payments", ["lease_id"])
    op.create_index("ix_property_rent_payments_organization_id", "property_rent_payments", ["organization_id"])
    op.create_index("ix_property_rent_payments_landlord_user_id", "property_rent_payments", ["landlord_user_id"])
    op.create_index("ix_property_rent_payments_created_by_user_id", "property_rent_payments", ["created_by_user_id"])
    op.create_index("ix_property_rent_payments_original_payment_id", "property_rent_payments", ["original_payment_id"])
    op.create_index("ix_property_rent_payments_payment_kind", "property_rent_payments", ["payment_kind"])
    op.create_index("ix_property_rent_payments_status", "property_rent_payments", ["status"])
    op.create_index("ix_property_rent_payments_paid_at", "property_rent_payments", ["paid_at"])


def downgrade() -> None:
    op.drop_table("property_rent_payments")
