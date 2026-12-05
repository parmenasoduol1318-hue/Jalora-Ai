"""Add persistent document organization metadata.

Revision ID: v1av_document_metadata
Revises: v1au_discover_sync
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1av_document_metadata"
down_revision = "v1au_discover_sync"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_column("documents", "metadata_json")
