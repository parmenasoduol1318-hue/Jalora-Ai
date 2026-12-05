"""Add auditable property listing fraud reports.

Revision ID: v1aa_property_listing_reports
Revises: v1z_property_management_workflow
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1aa_property_listing_reports"
down_revision = "v1z_property_management_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_listing_reports",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("listing_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reporter_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("resolution_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_listing_reports_listing_id", "property_listing_reports", ["listing_id"])
    op.create_index("ix_property_listing_reports_reporter_user_id", "property_listing_reports", ["reporter_user_id"])
    op.create_index("ix_property_listing_reports_reviewer_user_id", "property_listing_reports", ["reviewer_user_id"])
    op.create_index("ix_property_listing_reports_category", "property_listing_reports", ["category"])
    op.create_index("ix_property_listing_reports_status", "property_listing_reports", ["status"])


def downgrade() -> None:
    op.drop_table("property_listing_reports")
