"""Add append-only property offer negotiation history.

Revision ID: v1ag_property_offer_history
Revises: v1af_property_recently_viewed
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ag_property_offer_history"
down_revision = "v1af_property_recently_viewed"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_offer_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "offer_id",
            sa.String(32),
            sa.ForeignKey("property_offers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("amount", sa.Float(), nullable=True),
        sa.Column("terms", sa.Text(), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_offer_history_offer_id", "property_offer_history", ["offer_id"])
    op.create_index("ix_property_offer_history_actor_user_id", "property_offer_history", ["actor_user_id"])
    op.create_index("ix_property_offer_history_to_status", "property_offer_history", ["to_status"])


def downgrade() -> None:
    op.drop_table("property_offer_history")
