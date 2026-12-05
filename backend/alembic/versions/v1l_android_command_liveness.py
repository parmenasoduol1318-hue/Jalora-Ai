"""Track Android heartbeat and screen-command execution stages."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "v1l_android_command_liveness"
down_revision: Union[str, Sequence[str], None] = "v1k_remote_screen_commands"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("device_screen_commands") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.String(length=16),
            type_=sa.String(length=32),
            existing_nullable=False,
            existing_server_default="pending",
        )
        batch_op.add_column(
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(sa.Column("worker_id", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("execution_started_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "verification_started_at", sa.DateTime(timezone=True), nullable=True
            )
        )
        batch_op.add_column(sa.Column("last_error", sa.Text(), nullable=True))

    op.execute(
        "UPDATE device_screen_commands SET status = 'queued' WHERE status = 'pending'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE device_screen_commands SET status = 'pending' WHERE status = 'queued'"
    )
    with op.batch_alter_table("device_screen_commands") as batch_op:
        batch_op.drop_column("last_error")
        batch_op.drop_column("verification_started_at")
        batch_op.drop_column("execution_started_at")
        batch_op.drop_column("delivered_at")
        batch_op.drop_column("worker_id")
        batch_op.drop_column("retry_count")
        batch_op.alter_column(
            "status",
            existing_type=sa.String(length=32),
            type_=sa.String(length=16),
            existing_nullable=False,
            existing_server_default="pending",
        )
