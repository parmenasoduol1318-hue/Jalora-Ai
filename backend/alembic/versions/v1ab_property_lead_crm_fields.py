"""Expand Real Estate CRM lead assignment and activity fields.

Revision ID: v1ab_property_lead_crm_fields
Revises: v1aa_property_listing_reports
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ab_property_lead_crm_fields"
down_revision = "v1aa_property_listing_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("property_leads") as batch:
        batch.add_column(sa.Column("source", sa.String(32), nullable=False, server_default="marketplace"))
        batch.add_column(sa.Column("assigned_agent_user_id", sa.String(32), nullable=True))
        batch.add_column(sa.Column("follow_up_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("lost_reason", sa.String(255), nullable=False, server_default=""))
        batch.create_foreign_key(
            "fk_property_leads_assigned_agent_user_id_users",
            "users",
            ["assigned_agent_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index(
        "ix_property_leads_assigned_agent_user_id",
        "property_leads",
        ["assigned_agent_user_id"],
    )
    op.create_index("ix_property_leads_follow_up_at", "property_leads", ["follow_up_at"])

    op.create_table(
        "property_lead_activities",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "lead_id",
            sa.String(32),
            sa.ForeignKey("property_leads.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.String(32),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            sa.String(32),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("activity_type", sa.String(32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_property_lead_activities_lead_id", "property_lead_activities", ["lead_id"])
    op.create_index("ix_property_lead_activities_organization_id", "property_lead_activities", ["organization_id"])
    op.create_index("ix_property_lead_activities_actor_user_id", "property_lead_activities", ["actor_user_id"])
    op.create_index("ix_property_lead_activities_activity_type", "property_lead_activities", ["activity_type"])


def downgrade() -> None:
    op.drop_table("property_lead_activities")
    with op.batch_alter_table("property_leads") as batch:
        batch.drop_index("ix_property_leads_follow_up_at")
        batch.drop_index("ix_property_leads_assigned_agent_user_id")
        batch.drop_constraint(
            "fk_property_leads_assigned_agent_user_id_users",
            type_="foreignkey",
        )
        batch.drop_column("lost_reason")
        batch.drop_column("follow_up_at")
        batch.drop_column("assigned_agent_user_id")
        batch.drop_column("source")
