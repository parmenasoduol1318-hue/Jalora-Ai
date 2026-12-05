"""Add durable property recently-viewed history.

Revision ID: v1af_property_recently_viewed
Revises: v1ae_real_estate_agents
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1af_property_recently_viewed"
down_revision = "v1ae_real_estate_agents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_recently_viewed",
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
        sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id",
            "listing_id",
            name="uq_property_recently_viewed_user_listing",
        ),
    )
    op.create_index(
        "ix_property_recently_viewed_user_id",
        "property_recently_viewed",
        ["user_id"],
    )
    op.create_index(
        "ix_property_recently_viewed_listing_id",
        "property_recently_viewed",
        ["listing_id"],
    )


def downgrade() -> None:
    op.drop_table("property_recently_viewed")
