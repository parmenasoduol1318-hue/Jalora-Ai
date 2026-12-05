"""Add property leases, rent records and maintenance requests.

Revision ID: v1z_property_management_workflow
Revises: v1y_property_verification_workflow
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1z_property_management_workflow"
down_revision = "v1y_property_verification_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_leases",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("property_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("landlord_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_name", sa.String(255), nullable=False),
        sa.Column("tenant_email", sa.String(255), nullable=False, server_default=""),
        sa.Column("tenant_phone", sa.String(64), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rent_amount", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("rent_due_day", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("deposit_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_leases_property_id", "property_leases", ["property_id"])
    op.create_index("ix_property_leases_organization_id", "property_leases", ["organization_id"])
    op.create_index("ix_property_leases_landlord_user_id", "property_leases", ["landlord_user_id"])
    op.create_index("ix_property_leases_status", "property_leases", ["status"])

    op.create_table(
        "property_rent_records",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("lease_id", sa.String(32), sa.ForeignKey("property_leases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("landlord_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_due", sa.Float(), nullable=False),
        sa.Column("amount_received", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(32), nullable=False, server_default="due"),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reference", sa.String(255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_rent_records_lease_id", "property_rent_records", ["lease_id"])
    op.create_index("ix_property_rent_records_organization_id", "property_rent_records", ["organization_id"])
    op.create_index("ix_property_rent_records_landlord_user_id", "property_rent_records", ["landlord_user_id"])
    op.create_index("ix_property_rent_records_due_date", "property_rent_records", ["due_date"])
    op.create_index("ix_property_rent_records_status", "property_rent_records", ["status"])

    op.create_table(
        "property_maintenance_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("property_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("submitted_by_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assigned_to_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("urgency", sa.String(16), nullable=False, server_default="normal"),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("cost", sa.Float(), nullable=True),
        sa.Column("completion_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_maintenance_requests_property_id", "property_maintenance_requests", ["property_id"])
    op.create_index("ix_property_maintenance_requests_organization_id", "property_maintenance_requests", ["organization_id"])
    op.create_index("ix_property_maintenance_requests_submitted_by_user_id", "property_maintenance_requests", ["submitted_by_user_id"])
    op.create_index("ix_property_maintenance_requests_assigned_to_user_id", "property_maintenance_requests", ["assigned_to_user_id"])
    op.create_index("ix_property_maintenance_requests_urgency", "property_maintenance_requests", ["urgency"])
    op.create_index("ix_property_maintenance_requests_status", "property_maintenance_requests", ["status"])


def downgrade() -> None:
    op.drop_table("property_maintenance_requests")
    op.drop_table("property_rent_records")
    op.drop_table("property_leases")
