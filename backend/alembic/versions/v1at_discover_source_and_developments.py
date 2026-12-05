"""Add Discover source registry, imported source records and development units.

Revision ID: v1at_discover_network
Revises: v1as_property_expenses
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1at_discover_network"
down_revision = "v1as_property_expenses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_sources",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("connection_method", sa.String(32), nullable=False),
        sa.Column("country_coverage", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(32), nullable=False, server_default="configured"),
        sa.Column("sync_frequency", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("listing_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("display_permissions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("contact_routing", sa.String(32), nullable=False, server_default="jalora"),
        sa.Column("attribution_rules", sa.Text(), nullable=False, server_default=""),
        sa.Column("update_policy", sa.Text(), nullable=False, server_default=""),
        sa.Column("deletion_policy", sa.Text(), nullable=False, server_default=""),
        sa.Column("last_successful_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failure", sa.Text(), nullable=False, server_default=""),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("slug", name="uq_property_sources_slug"),
    )
    op.create_index("ix_property_sources_owner_user_id", "property_sources", ["owner_user_id"])
    op.create_index("ix_property_sources_organization_id", "property_sources", ["organization_id"])
    op.create_index("ix_property_sources_slug", "property_sources", ["slug"])
    op.create_index("ix_property_sources_source_type", "property_sources", ["source_type"])
    op.create_index("ix_property_sources_connection_method", "property_sources", ["connection_method"])
    op.create_index("ix_property_sources_status", "property_sources", ["status"])

    op.create_table(
        "property_source_records",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("source_id", sa.String(32), sa.ForeignKey("property_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("canonical_property_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True),
        sa.Column("external_listing_id", sa.String(255), nullable=False),
        sa.Column("external_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("normalized_data", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("original_data", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("availability_status", sa.String(32), nullable=False, server_default="unconfirmed"),
        sa.Column("freshness_status", sa.String(32), nullable=False, server_default="unconfirmed"),
        sa.Column("last_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duplicate_confidence", sa.Float(), nullable=True),
        sa.Column("conflict_status", sa.String(32), nullable=False, server_default="none"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("source_id", "external_listing_id", name="uq_property_source_external_listing"),
    )
    op.create_index("ix_property_source_records_source_id", "property_source_records", ["source_id"])
    op.create_index("ix_property_source_records_canonical_property_id", "property_source_records", ["canonical_property_id"])
    op.create_index("ix_property_source_records_external_listing_id", "property_source_records", ["external_listing_id"])
    op.create_index("ix_property_source_records_status", "property_source_records", ["status"])
    op.create_index("ix_property_source_records_availability_status", "property_source_records", ["availability_status"])
    op.create_index("ix_property_source_records_freshness_status", "property_source_records", ["freshness_status"])
    op.create_index("ix_property_source_records_conflict_status", "property_source_records", ["conflict_status"])

    op.create_table(
        "property_developments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("country", sa.String(2), nullable=False, server_default="KE"),
        sa.Column("city", sa.String(128), nullable=False, server_default=""),
        sa.Column("locality", sa.String(128), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="planned"),
        sa.Column("construction_status", sa.String(32), nullable=False, server_default=""),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("payment_plan_supported", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_developments_owner_user_id", "property_developments", ["owner_user_id"])
    op.create_index("ix_property_developments_organization_id", "property_developments", ["organization_id"])
    op.create_index("ix_property_developments_name", "property_developments", ["name"])
    op.create_index("ix_property_developments_country", "property_developments", ["country"])
    op.create_index("ix_property_developments_city", "property_developments", ["city"])
    op.create_index("ix_property_developments_status", "property_developments", ["status"])

    op.create_table(
        "property_development_units",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("development_id", sa.String(32), sa.ForeignKey("property_developments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("listing_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True),
        sa.Column("unit_reference", sa.String(64), nullable=False),
        sa.Column("unit_type", sa.String(32), nullable=False),
        sa.Column("floor", sa.String(32), nullable=False, server_default=""),
        sa.Column("bedrooms", sa.Integer(), nullable=True),
        sa.Column("bathrooms", sa.Integer(), nullable=True),
        sa.Column("area_sqm", sa.Float(), nullable=True),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("availability_status", sa.String(32), nullable=False, server_default="available"),
        sa.Column("specifications", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("development_id", "unit_reference", name="uq_property_development_unit_reference"),
    )
    op.create_index("ix_property_development_units_development_id", "property_development_units", ["development_id"])
    op.create_index("ix_property_development_units_listing_id", "property_development_units", ["listing_id"])
    op.create_index("ix_property_development_units_unit_reference", "property_development_units", ["unit_reference"])
    op.create_index("ix_property_development_units_unit_type", "property_development_units", ["unit_type"])
    op.create_index("ix_property_development_units_availability_status", "property_development_units", ["availability_status"])


def downgrade() -> None:
    op.drop_table("property_development_units")
    op.drop_table("property_developments")
    op.drop_table("property_source_records")
    op.drop_table("property_sources")
