"""Add user-owned saved property collections.

Revision ID: v1w_saved_properties
Revises: v1v_property_listing_lifecycle
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1w_saved_properties"
down_revision = "v1v_property_listing_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_saved_listings",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "listing_id",
            sa.String(32),
            sa.ForeignKey("property_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("collection", sa.String(100), nullable=False, server_default="Favourites"),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id",
            "listing_id",
            name="uq_property_saved_listings_user_listing",
        ),
    )
    op.create_index("ix_property_saved_listings_user_id", "property_saved_listings", ["user_id"])
    op.create_index("ix_property_saved_listings_listing_id", "property_saved_listings", ["listing_id"])


def downgrade() -> None:
    op.drop_table("property_saved_listings")
