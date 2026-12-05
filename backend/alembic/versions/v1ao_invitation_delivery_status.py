"""Track organization invitation delivery status separately from creation.

Revision ID: v1ao_invitation_delivery_status
Revises: v1an_org_profiles_member_status_audit
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ao_invitation_delivery_status"
down_revision = "v1an_org_profiles_member_status_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("organization_invitations", sa.Column("delivery_status", sa.String(32), nullable=False, server_default="not_configured"))
    op.add_column("organization_invitations", sa.Column("delivery_provider", sa.String(32), nullable=False, server_default=""))
    op.add_column("organization_invitations", sa.Column("delivery_message_id", sa.String(255), nullable=False, server_default=""))
    op.add_column("organization_invitations", sa.Column("delivery_error", sa.Text(), nullable=False, server_default=""))
    op.add_column("organization_invitations", sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_organization_invitations_delivery_status", "organization_invitations", ["delivery_status"])


def downgrade() -> None:
    op.drop_index("ix_organization_invitations_delivery_status", table_name="organization_invitations")
    op.drop_column("organization_invitations", "delivered_at")
    op.drop_column("organization_invitations", "delivery_error")
    op.drop_column("organization_invitations", "delivery_message_id")
    op.drop_column("organization_invitations", "delivery_provider")
    op.drop_column("organization_invitations", "delivery_status")
