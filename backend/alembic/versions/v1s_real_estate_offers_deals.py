"""Real-estate offers and deal progression.

Revision ID: v1s_real_estate_deals
Revises: v1r_organizations
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1s_real_estate_deals"
down_revision = "v1r_organizations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_offers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("listing_id", sa.String(32), sa.ForeignKey("property_listings.id"), nullable=False),
        sa.Column("lead_id", sa.String(32), sa.ForeignKey("property_leads.id"), nullable=True),
        sa.Column("buyer_name", sa.String(255), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("terms", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_offers_owner_id", "property_offers", ["owner_id"])
    op.create_index("ix_property_offers_organization_id", "property_offers", ["organization_id"])
    op.create_index("ix_property_offers_listing_id", "property_offers", ["listing_id"])
    op.create_index("ix_property_offers_lead_id", "property_offers", ["lead_id"])
    op.create_index("ix_property_offers_status", "property_offers", ["status"])

    op.create_table(
        "property_deals",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("owner_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("listing_id", sa.String(32), sa.ForeignKey("property_listings.id"), nullable=False),
        sa.Column("offer_id", sa.String(32), sa.ForeignKey("property_offers.id"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="negotiation"),
        sa.Column("stage_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_deals_owner_id", "property_deals", ["owner_id"])
    op.create_index("ix_property_deals_organization_id", "property_deals", ["organization_id"])
    op.create_index("ix_property_deals_listing_id", "property_deals", ["listing_id"])
    op.create_index("ix_property_deals_offer_id", "property_deals", ["offer_id"])
    op.create_index("ix_property_deals_status", "property_deals", ["status"])


def downgrade() -> None:
    op.drop_table("property_deals")
    op.drop_table("property_offers")
