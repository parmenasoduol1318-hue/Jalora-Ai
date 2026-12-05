"""Staged subscription plans, entitlements and usage ledger.

Revision ID: v1t_subscription_usage
Revises: v1s_real_estate_deals
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1t_subscription_usage"
down_revision = "v1s_real_estate_deals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "subscription_plans",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(1024), nullable=False, server_default=""),
        sa.Column("monthly_price_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="KES"),
        sa.Column("entitlements", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_subscription_plans_code", "subscription_plans", ["code"], unique=True)

    op.create_table(
        "user_subscriptions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("plan_code", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="sandbox"),
        sa.Column("provider", sa.String(32), nullable=False, server_default="none"),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_subscriptions_user_id", "user_subscriptions", ["user_id"], unique=True)
    op.create_index("ix_user_subscriptions_organization_id", "user_subscriptions", ["organization_id"])
    op.create_index("ix_user_subscriptions_plan_code", "user_subscriptions", ["plan_code"])

    op.create_table(
        "usage_ledger",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("organization_id", sa.String(32), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("metric", sa.String(64), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("source", sa.String(64), nullable=False, server_default="system"),
        sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_usage_ledger_user_id", "usage_ledger", ["user_id"])
    op.create_index("ix_usage_ledger_organization_id", "usage_ledger", ["organization_id"])
    op.create_index("ix_usage_ledger_metric", "usage_ledger", ["metric"])

    op.bulk_insert(
        sa.table(
            "subscription_plans",
            sa.column("id", sa.String()),
            sa.column("code", sa.String()),
            sa.column("name", sa.String()),
            sa.column("description", sa.String()),
            sa.column("monthly_price_minor", sa.Integer()),
            sa.column("currency", sa.String()),
            sa.column("entitlements", sa.JSON()),
            sa.column("active", sa.Boolean()),
            sa.column("created_at", sa.DateTime(timezone=True)),
        ),
        [],
    )


def downgrade() -> None:
    op.drop_table("usage_ledger")
    op.drop_table("user_subscriptions")
    op.drop_table("subscription_plans")
