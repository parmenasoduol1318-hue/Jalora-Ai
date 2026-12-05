"""Organization RBAC and tenant scoping.

Revision ID: v1r_organizations
Revises: v1q_real_estate_mvp
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1r_organizations"
down_revision = "v1q_real_estate_mvp"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("country", sa.String(2), nullable=False, server_default="KE"),
        sa.Column("created_by_user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)
    op.create_index("ix_organizations_created_by_user_id", "organizations", ["created_by_user_id"])

    op.create_table(
        "organization_members",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="member"),
        sa.Column("invited_by_user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_member"),
    )
    op.create_index("ix_organization_members_organization_id", "organization_members", ["organization_id"])
    op.create_index("ix_organization_members_user_id", "organization_members", ["user_id"])
    op.create_index("ix_organization_members_role", "organization_members", ["role"])

    op.create_table(
        "organization_invitations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="member"),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("invited_by_user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_organization_invitations_organization_id", "organization_invitations", ["organization_id"])
    op.create_index("ix_organization_invitations_email", "organization_invitations", ["email"])
    op.create_index("ix_organization_invitations_token_hash", "organization_invitations", ["token_hash"], unique=True)
    op.create_index("ix_organization_invitations_invited_by_user_id", "organization_invitations", ["invited_by_user_id"])

    with op.batch_alter_table("property_listings") as batch:
        batch.add_column(sa.Column("organization_id", sa.String(32), nullable=True))
        batch.create_index("ix_property_listings_organization_id", ["organization_id"])
        batch.create_foreign_key("fk_property_listings_organization_id", "organizations", ["organization_id"], ["id"])
    with op.batch_alter_table("property_leads") as batch:
        batch.add_column(sa.Column("organization_id", sa.String(32), nullable=True))
        batch.create_index("ix_property_leads_organization_id", ["organization_id"])
        batch.create_foreign_key("fk_property_leads_organization_id", "organizations", ["organization_id"], ["id"])
    with op.batch_alter_table("property_viewings") as batch:
        batch.add_column(sa.Column("organization_id", sa.String(32), nullable=True))
        batch.create_index("ix_property_viewings_organization_id", ["organization_id"])
        batch.create_foreign_key("fk_property_viewings_organization_id", "organizations", ["organization_id"], ["id"])
    with op.batch_alter_table("property_saved_searches") as batch:
        batch.add_column(sa.Column("organization_id", sa.String(32), nullable=True))
        batch.create_index("ix_property_saved_searches_organization_id", ["organization_id"])
        batch.create_foreign_key("fk_property_saved_searches_organization_id", "organizations", ["organization_id"], ["id"])


def downgrade() -> None:
    for table in ("property_saved_searches", "property_viewings", "property_leads", "property_listings"):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"fk_{table}_organization_id", type_= "foreignkey")
            batch.drop_index(f"ix_{table}_organization_id")
            batch.drop_column("organization_id")
    op.drop_table("organization_invitations")
    op.drop_table("organization_members")
    op.drop_table("organizations")
