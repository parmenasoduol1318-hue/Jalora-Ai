"""Add target-approved Android screen-control commands."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "v1k_remote_screen_commands"
down_revision: Union[str, Sequence[str], None] = "v1j_schedule_schema_reconcile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "device_screen_commands",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=32),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column(
            "device_id",
            sa.String(length=32),
            sa.ForeignKey("device_connections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("result_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_device_screen_commands_user_id",
        "device_screen_commands",
        ["user_id"],
    )
    op.create_index(
        "ix_device_screen_commands_device_id",
        "device_screen_commands",
        ["device_id"],
    )
    op.create_index(
        "ix_device_screen_commands_status",
        "device_screen_commands",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index("ix_device_screen_commands_status", table_name="device_screen_commands")
    op.drop_index("ix_device_screen_commands_device_id", table_name="device_screen_commands")
    op.drop_index("ix_device_screen_commands_user_id", table_name="device_screen_commands")
    op.drop_table("device_screen_commands")
