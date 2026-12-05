"""Add auditable Discover source synchronization runs.

Revision ID: v1au_discover_sync
Revises: v1at_discover_network
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1au_discover_sync"
down_revision = "v1at_discover_network"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_source_sync_runs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("source_id", sa.String(32), sa.ForeignKey("property_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("initiated_by_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="running"),
        sa.Column("action", sa.String(32), nullable=False, server_default="import"),
        sa.Column("records_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_withdrawn", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(64), nullable=False, server_default=""),
        sa.Column("error_detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_property_source_sync_runs_source_id", "property_source_sync_runs", ["source_id"])
    op.create_index("ix_property_source_sync_runs_initiated_by_user_id", "property_source_sync_runs", ["initiated_by_user_id"])
    op.create_index("ix_property_source_sync_runs_status", "property_source_sync_runs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_property_source_sync_runs_status", table_name="property_source_sync_runs")
    op.drop_index("ix_property_source_sync_runs_initiated_by_user_id", table_name="property_source_sync_runs")
    op.drop_index("ix_property_source_sync_runs_source_id", table_name="property_source_sync_runs")
    op.drop_table("property_source_sync_runs")
