"""Require explicit transaction routing consent for property sources."""

import sqlalchemy as sa

from alembic import op

revision = "v1az_property_transaction_authorization"
down_revision = "v1ay_continuous_idea_projects"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "property_listings",
        sa.Column(
            "jalora_transaction_authorized",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.add_column(
        "property_sources",
        sa.Column(
            "jalora_transaction_authorized",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("property_sources", "jalora_transaction_authorized")
    op.drop_column("property_listings", "jalora_transaction_authorized")
