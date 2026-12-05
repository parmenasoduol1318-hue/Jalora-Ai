"""Real-estate listing and CRM MVP tables.

Revision ID: v1q_real_estate_mvp
Revises: v1p_android_screen_poller_liveness
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1q_real_estate_mvp"
down_revision = "v1p_android_screen_poller_liveness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_listings",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("listing_type", sa.String(16), nullable=False, server_default="sale"),
        sa.Column("property_type", sa.String(32), nullable=False, server_default="residential"),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("verification_status", sa.String(16), nullable=False, server_default="unverified"),
        sa.Column("country", sa.String(2), nullable=False, server_default="KE"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("city", sa.String(128), nullable=False, server_default=""),
        sa.Column("locality", sa.String(128), nullable=False, server_default=""),
        sa.Column("address", sa.String(255), nullable=False, server_default=""),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("rental_period", sa.String(16), nullable=False, server_default=""),
        sa.Column("bedrooms", sa.Integer(), nullable=True),
        sa.Column("bathrooms", sa.Integer(), nullable=True),
        sa.Column("area_sqm", sa.Float(), nullable=True),
        sa.Column("amenities", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("media_urls", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("source", sa.String(64), nullable=False, server_default="owner"),
        sa.Column("source_url", sa.String(1024), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_listings_user_id", "property_listings", ["user_id"])
    op.create_index("ix_property_listings_title", "property_listings", ["title"])
    op.create_index("ix_property_listings_listing_type", "property_listings", ["listing_type"])
    op.create_index("ix_property_listings_property_type", "property_listings", ["property_type"])
    op.create_index("ix_property_listings_status", "property_listings", ["status"])
    op.create_index("ix_property_listings_verification_status", "property_listings", ["verification_status"])
    op.create_index("ix_property_listings_country", "property_listings", ["country"])
    op.create_index("ix_property_listings_currency", "property_listings", ["currency"])
    op.create_index("ix_property_listings_city", "property_listings", ["city"])
    op.create_index("ix_property_listings_locality", "property_listings", ["locality"])

    op.create_table(
        "property_leads",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("listing_id", sa.String(32), sa.ForeignKey("property_listings.id"), nullable=True),
        sa.Column("created_by_user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, server_default=""),
        sa.Column("phone", sa.String(64), nullable=False, server_default=""),
        sa.Column("stage", sa.String(32), nullable=False, server_default="new"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_leads_owner_id", "property_leads", ["owner_id"])
    op.create_index("ix_property_leads_listing_id", "property_leads", ["listing_id"])
    op.create_index("ix_property_leads_created_by_user_id", "property_leads", ["created_by_user_id"])
    op.create_index("ix_property_leads_stage", "property_leads", ["stage"])

    op.create_table(
        "property_viewings",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("listing_id", sa.String(32), sa.ForeignKey("property_listings.id"), nullable=False),
        sa.Column("lead_id", sa.String(32), sa.ForeignKey("property_leads.id"), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="requested"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_viewings_owner_id", "property_viewings", ["owner_id"])
    op.create_index("ix_property_viewings_listing_id", "property_viewings", ["listing_id"])
    op.create_index("ix_property_viewings_lead_id", "property_viewings", ["lead_id"])
    op.create_index("ix_property_viewings_status", "property_viewings", ["status"])

    op.create_table(
        "property_saved_searches",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("filters", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_saved_searches_user_id", "property_saved_searches", ["user_id"])


def downgrade() -> None:
    op.drop_table("property_saved_searches")
    op.drop_table("property_viewings")
    op.drop_table("property_leads")
    op.drop_table("property_listings")
