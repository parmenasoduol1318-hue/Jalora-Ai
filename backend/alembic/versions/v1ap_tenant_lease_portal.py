"""Add secure tenant account links to property leases.

Revision ID: v1ap_tenant_lease_portal
Revises: v1aa_device_location_reporting
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ap_tenant_lease_portal"
down_revision = "v1aa_device_location_reporting"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("property_leases") as batch_op:
        batch_op.add_column(
            sa.Column(
                "tenant_user_id",
                sa.String(32),
                sa.ForeignKey(
                    "users.id",
                    ondelete="SET NULL",
                    name="fk_property_leases_tenant_user_id_users",
                ),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column("tenant_invitation_token_hash", sa.String(64), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "tenant_invitation_expires_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.create_index(
            "ix_property_leases_tenant_user_id",
            ["tenant_user_id"],
        )
        batch_op.create_index(
            "uq_property_leases_tenant_invitation_token_hash",
            ["tenant_invitation_token_hash"],
            unique=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("property_leases") as batch_op:
        batch_op.drop_index("uq_property_leases_tenant_invitation_token_hash")
        batch_op.drop_index("ix_property_leases_tenant_user_id")
        batch_op.drop_column("tenant_invitation_expires_at")
        batch_op.drop_column("tenant_invitation_token_hash")
        batch_op.drop_column("tenant_user_id")
