"""Add Real Estate agent profiles and listing assignment.

Revision ID: v1ae_real_estate_agents
Revises: v1ad_property_complete_specs
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ae_real_estate_agents"
down_revision = "v1ad_property_complete_specs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "property_listings",
        sa.Column("assigned_agent_user_id", sa.String(32), nullable=True),
    )
    op.create_index(
        "ix_property_listings_assigned_agent_user_id",
        "property_listings",
        ["assigned_agent_user_id"],
    )
    op.create_table(
        "real_estate_agent_profiles",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("license_number", sa.String(128), nullable=False, server_default=""),
        sa.Column("bio", sa.Text(), nullable=False, server_default=""),
        sa.Column("specializations", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("verification_status", sa.String(32), nullable=False, server_default="unverified"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_real_estate_agent_profiles_user_id"),
    )
    op.create_index("ix_real_estate_agent_profiles_user_id", "real_estate_agent_profiles", ["user_id"])
    op.create_index("ix_real_estate_agent_profiles_organization_id", "real_estate_agent_profiles", ["organization_id"])
    op.create_index("ix_real_estate_agent_profiles_verification_status", "real_estate_agent_profiles", ["verification_status"])


def downgrade() -> None:
    op.drop_table("real_estate_agent_profiles")
    op.drop_index(
        "ix_property_listings_assigned_agent_user_id",
        table_name="property_listings",
    )
    op.drop_column("property_listings", "assigned_agent_user_id")
