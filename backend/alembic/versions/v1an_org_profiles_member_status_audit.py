"""Add organization profiles, member status and audit events.

Revision ID: v1an_org_profiles_member_status_audit
Revises: v1am_property_maintenance_history
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1an_org_profiles_member_status_audit"
down_revision = "v1am_property_maintenance_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("organizations", sa.Column("business_type", sa.String(32), nullable=False, server_default="business"))
    op.add_column("organizations", sa.Column("description", sa.String(2000), nullable=False, server_default=""))
    op.add_column("organization_members", sa.Column("status", sa.String(32), nullable=False, server_default="active"))
    op.create_index("ix_organization_members_status", "organization_members", ["status"])
    op.create_table(
        "organization_audit_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("actor_user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=False, server_default=""),
        sa.Column("target_id", sa.String(64), nullable=False, server_default=""),
        sa.Column("details", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_organization_audit_events_organization_id", "organization_audit_events", ["organization_id"])
    op.create_index("ix_organization_audit_events_actor_user_id", "organization_audit_events", ["actor_user_id"])
    op.create_index("ix_organization_audit_events_action", "organization_audit_events", ["action"])


def downgrade() -> None:
    op.drop_table("organization_audit_events")
    op.drop_index("ix_organization_members_status", table_name="organization_members")
    op.drop_column("organization_members", "status")
    op.drop_column("organizations", "description")
    op.drop_column("organizations", "business_type")
