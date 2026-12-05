"""Add authorized last-known device location reporting.

Revision ID: v1aa_device_location_reporting
Revises: v1z_property_management_workflow
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1aa_device_location_reporting"
down_revision = (
    "v1ao_invitation_delivery_status",
    "v1z_property_management_workflow",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "device_connections",
        sa.Column("last_location_lat", sa.Float(), nullable=True),
    )
    op.add_column(
        "device_connections",
        sa.Column("last_location_lon", sa.Float(), nullable=True),
    )
    op.add_column(
        "device_connections",
        sa.Column("last_location_accuracy_m", sa.Float(), nullable=True),
    )
    op.add_column(
        "device_connections",
        sa.Column("last_location_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "device_connections",
        sa.Column(
            "last_location_captured_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("device_connections", "last_location_captured_at")
    op.drop_column("device_connections", "last_location_at")
    op.drop_column("device_connections", "last_location_accuracy_m")
    op.drop_column("device_connections", "last_location_lon")
    op.drop_column("device_connections", "last_location_lat")
