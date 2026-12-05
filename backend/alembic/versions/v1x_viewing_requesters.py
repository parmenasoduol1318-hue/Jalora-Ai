"""Track who requested a property viewing.

Revision ID: v1x_viewing_requesters
Revises: v1w_saved_properties
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1x_viewing_requesters"
down_revision = "v1w_saved_properties"
branch_labels = None
depends_on = None
FK_NAMING = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}


def upgrade() -> None:
    with op.batch_alter_table("property_viewings", naming_convention=FK_NAMING) as batch_op:
        batch_op.add_column(
            sa.Column(
                "requested_by_user_id",
                sa.String(32),
                sa.ForeignKey(
                    "users.id",
                    name="fk_property_viewings_requested_by_user_id_users",
                    ondelete="SET NULL",
                ),
                nullable=True,
            )
        )
    op.create_index(
        "ix_property_viewings_requested_by_user_id",
        "property_viewings",
        ["requested_by_user_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_property_viewings_requested_by_user_id", table_name="property_viewings")
    with op.batch_alter_table("property_viewings", naming_convention=FK_NAMING) as batch_op:
        batch_op.drop_column("requested_by_user_id")
