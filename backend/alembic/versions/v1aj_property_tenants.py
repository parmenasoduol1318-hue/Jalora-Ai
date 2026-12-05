"""Add landlord tenant records linked to properties and leases.

Revision ID: v1aj_property_tenants
Revises: v1ai_property_rent_payments
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1aj_property_tenants"
down_revision = "v1ai_property_rent_payments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_tenants",
        sa.Column("id", sa.String(32), primary_key=True),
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
            "property_id",
            sa.String(32),
            sa.ForeignKey("property_listings.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "lease_id",
            sa.String(32),
            sa.ForeignKey("property_leases.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, server_default=""),
        sa.Column("phone", sa.String(64), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_tenants_organization_id", "property_tenants", ["organization_id"])
    op.create_index("ix_property_tenants_landlord_user_id", "property_tenants", ["landlord_user_id"])
    op.create_index("ix_property_tenants_property_id", "property_tenants", ["property_id"])
    op.create_index("ix_property_tenants_lease_id", "property_tenants", ["lease_id"])
    op.create_index("ix_property_tenants_name", "property_tenants", ["name"])
    op.create_index("ix_property_tenants_status", "property_tenants", ["status"])


def downgrade() -> None:
    op.drop_table("property_tenants")
