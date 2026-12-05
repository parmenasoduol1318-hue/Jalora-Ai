"""Add append-only lease history and property inspections.

Revision ID: v1ak_property_lease_inspection_history
Revises: v1aj_property_tenants
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ak_property_lease_inspection_history"
down_revision = "v1aj_property_tenants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_lease_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("lease_id", sa.String(32), sa.ForeignKey("property_leases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rent_amount", sa.Float(), nullable=True),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_lease_history_lease_id", "property_lease_history", ["lease_id"])
    op.create_index("ix_property_lease_history_actor_user_id", "property_lease_history", ["actor_user_id"])
    op.create_index("ix_property_lease_history_to_status", "property_lease_history", ["to_status"])

    op.create_table(
        "property_inspections",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("property_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lease_id", sa.String(32), sa.ForeignKey("property_leases.id", ondelete="SET NULL"), nullable=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("inspector_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("inspection_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="scheduled"),
        sa.Column("checklist", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("findings", sa.Text(), nullable=False, server_default=""),
        sa.Column("follow_up_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_inspections_property_id", "property_inspections", ["property_id"])
    op.create_index("ix_property_inspections_lease_id", "property_inspections", ["lease_id"])
    op.create_index("ix_property_inspections_organization_id", "property_inspections", ["organization_id"])
    op.create_index("ix_property_inspections_inspector_user_id", "property_inspections", ["inspector_user_id"])
    op.create_index("ix_property_inspections_inspection_date", "property_inspections", ["inspection_date"])
    op.create_index("ix_property_inspections_status", "property_inspections", ["status"])


def downgrade() -> None:
    op.drop_table("property_inspections")
    op.drop_table("property_lease_history")
