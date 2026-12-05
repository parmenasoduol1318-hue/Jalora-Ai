"""Link rental leases to the enquiry that converted.

Revision ID: v1aq_property_lease_lead_link
Revises: v1ap_tenant_lease_portal
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1aq_property_lease_lead_link"
down_revision = "v1ap_tenant_lease_portal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("property_leases") as batch_op:
        batch_op.add_column(
            sa.Column(
                "lead_id",
                sa.String(32),
                sa.ForeignKey(
                    "property_leads.id",
                    ondelete="SET NULL",
                    name="fk_property_leases_lead_id_property_leads",
                ),
                nullable=True,
            )
        )
        batch_op.create_index("uq_property_leases_lead_id", ["lead_id"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("property_leases") as batch_op:
        batch_op.drop_index("uq_property_leases_lead_id")
        batch_op.drop_column("lead_id")
