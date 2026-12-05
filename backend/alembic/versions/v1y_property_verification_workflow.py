"""Add auditable property verification submissions and decisions.

Revision ID: v1y_property_verification_workflow
Revises: v1x_viewing_requesters
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1y_property_verification_workflow"
down_revision = "v1x_viewing_requesters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "property_verifications",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "listing_id",
            sa.String(32),
            sa.ForeignKey("property_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.String(32),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "submitted_by_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verification_type", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("evidence_description", sa.Text(), nullable=False),
        sa.Column("evidence_document_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("decision_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_property_verifications_listing_id",
        "property_verifications",
        ["listing_id"],
    )
    op.create_index(
        "ix_property_verifications_organization_id",
        "property_verifications",
        ["organization_id"],
    )
    op.create_index(
        "ix_property_verifications_submitted_by_user_id",
        "property_verifications",
        ["submitted_by_user_id"],
    )
    op.create_index(
        "ix_property_verifications_reviewer_user_id",
        "property_verifications",
        ["reviewer_user_id"],
    )
    op.create_index(
        "ix_property_verifications_verification_type",
        "property_verifications",
        ["verification_type"],
    )
    op.create_index(
        "ix_property_verifications_status",
        "property_verifications",
        ["status"],
    )
    op.create_table(
        "property_verification_audit",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "verification_id",
            sa.String(32),
            sa.ForeignKey("property_verifications.id", ondelete="CASCADE"),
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
    op.create_index(
        "ix_property_verification_audit_verification_id",
        "property_verification_audit",
        ["verification_id"],
    )
    op.create_index(
        "ix_property_verification_audit_actor_user_id",
        "property_verification_audit",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_property_verification_audit_to_status",
        "property_verification_audit",
        ["to_status"],
    )


def downgrade() -> None:
    op.drop_table("property_verification_audit")
    op.drop_table("property_verifications")
