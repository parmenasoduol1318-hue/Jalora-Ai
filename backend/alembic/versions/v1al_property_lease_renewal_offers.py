"""Add auditable lease renewal offers and responses.

Revision ID: v1al_property_lease_renewal_offers
Revises: v1ak_property_lease_inspection_history
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1al_property_lease_renewal_offers"
down_revision = "v1ak_property_lease_inspection_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_lease_renewal_offers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("lease_id", sa.String(32), sa.ForeignKey("property_leases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("property_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("offered_by_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="sent"),
        sa.Column("terms", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("response_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("offered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_lease_renewal_offers_lease_id", "property_lease_renewal_offers", ["lease_id"])
    op.create_index("ix_property_lease_renewal_offers_property_id", "property_lease_renewal_offers", ["property_id"])
    op.create_index("ix_property_lease_renewal_offers_organization_id", "property_lease_renewal_offers", ["organization_id"])
    op.create_index("ix_property_lease_renewal_offers_offered_by_user_id", "property_lease_renewal_offers", ["offered_by_user_id"])
    op.create_index("ix_property_lease_renewal_offers_status", "property_lease_renewal_offers", ["status"])


def downgrade() -> None:
    op.drop_table("property_lease_renewal_offers")
