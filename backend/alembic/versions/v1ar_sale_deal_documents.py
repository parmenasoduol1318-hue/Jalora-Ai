"""Add sale-deal document drafting, review and executed-copy tracking.

Revision ID: v1ar_sale_deal_documents
Revises: v1aq_property_lease_lead_link
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ar_sale_deal_documents"
down_revision = "v1aq_property_lease_lead_link"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_deal_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "deal_id",
            sa.String(32),
            sa.ForeignKey("property_deals.id", ondelete="CASCADE"),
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
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_deal_history_deal_id", "property_deal_history", ["deal_id"])
    op.create_index(
        "ix_property_deal_history_actor_user_id",
        "property_deal_history",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_property_deal_history_to_status",
        "property_deal_history",
        ["to_status"],
    )
    op.create_table(
        "property_deal_documents",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "deal_id",
            sa.String(32),
            sa.ForeignKey("property_deals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column(
            "created_by_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reviewed_by_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_note", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "executed_copy_document_id",
            sa.String(32),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_property_deal_documents_deal_id",
        "property_deal_documents",
        ["deal_id"],
    )
    op.create_index(
        "ix_property_deal_documents_status",
        "property_deal_documents",
        ["status"],
    )
    op.create_index(
        "ix_property_deal_documents_created_by_user_id",
        "property_deal_documents",
        ["created_by_user_id"],
    )
    op.create_index(
        "ix_property_deal_documents_reviewed_by_user_id",
        "property_deal_documents",
        ["reviewed_by_user_id"],
    )
    op.create_index(
        "ix_property_deal_documents_executed_copy_document_id",
        "property_deal_documents",
        ["executed_copy_document_id"],
    )
    op.create_table(
        "property_deal_document_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "deal_document_id",
            sa.String(32),
            sa.ForeignKey("property_deal_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_property_deal_document_history_deal_document_id",
        "property_deal_document_history",
        ["deal_document_id"],
    )
    op.create_index(
        "ix_property_deal_document_history_actor_user_id",
        "property_deal_document_history",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_property_deal_document_history_action",
        "property_deal_document_history",
        ["action"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_property_deal_document_history_action",
        table_name="property_deal_document_history",
    )
    op.drop_index(
        "ix_property_deal_document_history_actor_user_id",
        table_name="property_deal_document_history",
    )
    op.drop_index(
        "ix_property_deal_document_history_deal_document_id",
        table_name="property_deal_document_history",
    )
    op.drop_table("property_deal_document_history")
    op.drop_index(
        "ix_property_deal_documents_executed_copy_document_id",
        table_name="property_deal_documents",
    )
    op.drop_index(
        "ix_property_deal_documents_reviewed_by_user_id",
        table_name="property_deal_documents",
    )
    op.drop_index(
        "ix_property_deal_documents_created_by_user_id",
        table_name="property_deal_documents",
    )
    op.drop_index(
        "ix_property_deal_documents_status",
        table_name="property_deal_documents",
    )
    op.drop_index(
        "ix_property_deal_documents_deal_id",
        table_name="property_deal_documents",
    )
    op.drop_table("property_deal_documents")
    op.drop_index("ix_property_deal_history_to_status", table_name="property_deal_history")
    op.drop_index(
        "ix_property_deal_history_actor_user_id",
        table_name="property_deal_history",
    )
    op.drop_index("ix_property_deal_history_deal_id", table_name="property_deal_history")
    op.drop_table("property_deal_history")
