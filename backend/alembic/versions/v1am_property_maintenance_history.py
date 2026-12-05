"""Add maintenance categories, lease links, attachments and status history.

Revision ID: v1am_property_maintenance_history
Revises: v1al_property_lease_renewal_offers
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1am_property_maintenance_history"
down_revision = "v1al_property_lease_renewal_offers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "property_maintenance_requests",
        sa.Column("lease_id", sa.String(32), nullable=True),
    )
    op.add_column(
        "property_maintenance_requests",
        sa.Column("category", sa.String(32), nullable=False, server_default="general"),
    )
    op.add_column(
        "property_maintenance_requests",
        sa.Column("attachment_document_ids", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.create_index(
        "ix_property_maintenance_requests_lease_id",
        "property_maintenance_requests",
        ["lease_id"],
    )
    op.create_index(
        "ix_property_maintenance_requests_category",
        "property_maintenance_requests",
        ["category"],
    )

    op.create_table(
        "property_maintenance_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("maintenance_id", sa.String(32), sa.ForeignKey("property_maintenance_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("cost", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_maintenance_history_maintenance_id", "property_maintenance_history", ["maintenance_id"])
    op.create_index("ix_property_maintenance_history_actor_user_id", "property_maintenance_history", ["actor_user_id"])
    op.create_index("ix_property_maintenance_history_to_status", "property_maintenance_history", ["to_status"])


def downgrade() -> None:
    op.drop_table("property_maintenance_history")
    op.drop_index("ix_property_maintenance_requests_category", table_name="property_maintenance_requests")
    op.drop_index("ix_property_maintenance_requests_lease_id", table_name="property_maintenance_requests")
    op.drop_column("property_maintenance_requests", "attachment_document_ids")
    op.drop_column("property_maintenance_requests", "category")
    op.drop_column("property_maintenance_requests", "lease_id")
