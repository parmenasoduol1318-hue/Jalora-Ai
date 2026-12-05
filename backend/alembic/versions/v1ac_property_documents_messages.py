"""Add private property documents and property-specific conversations.

Revision ID: v1ac_property_documents_messages
Revises: v1ab_property_lead_crm_fields
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ac_property_documents_messages"
down_revision = "v1ab_property_lead_crm_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_documents",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("listing_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("owner_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(32), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="submitted"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_documents_listing_id", "property_documents", ["listing_id"])
    op.create_index("ix_property_documents_organization_id", "property_documents", ["organization_id"])
    op.create_index("ix_property_documents_owner_user_id", "property_documents", ["owner_user_id"])
    op.create_index("ix_property_documents_document_id", "property_documents", ["document_id"])
    op.create_index("ix_property_documents_category", "property_documents", ["category"])
    op.create_index("ix_property_documents_status", "property_documents", ["status"])

    op.create_table(
        "property_conversations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("listing_id", sa.String(32), sa.ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_id", sa.String(32), sa.ForeignKey("property_leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("owner_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("participant_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_conversations_listing_id", "property_conversations", ["listing_id"])
    op.create_index("ix_property_conversations_lead_id", "property_conversations", ["lead_id"])
    op.create_index("ix_property_conversations_organization_id", "property_conversations", ["organization_id"])
    op.create_index("ix_property_conversations_owner_user_id", "property_conversations", ["owner_user_id"])
    op.create_index("ix_property_conversations_participant_user_id", "property_conversations", ["participant_user_id"])

    op.create_table(
        "property_conversation_messages",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("conversation_id", sa.String(32), sa.ForeignKey("property_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("attachment_document_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_conversation_messages_conversation_id", "property_conversation_messages", ["conversation_id"])
    op.create_index("ix_property_conversation_messages_sender_user_id", "property_conversation_messages", ["sender_user_id"])


def downgrade() -> None:
    op.drop_table("property_conversation_messages")
    op.drop_table("property_conversations")
    op.drop_table("property_documents")
