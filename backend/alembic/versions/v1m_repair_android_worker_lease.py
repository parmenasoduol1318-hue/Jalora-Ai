"""Ensure screen commands persist worker ownership."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "v1m_repair_android_worker_lease"
down_revision: Union[str, Sequence[str], None] = "v1l_android_command_liveness"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if bool(getattr(op.get_context(), "as_sql", False)):
        op.add_column(
            "device_screen_commands",
            sa.Column("worker_id", sa.String(length=64), nullable=True),
        )
        return
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("device_screen_commands")
    }
    if "worker_id" not in columns:
        op.add_column(
            "device_screen_commands",
            sa.Column("worker_id", sa.String(length=64), nullable=True),
        )


def downgrade() -> None:
    # v1l may already have created this column, so removing it here is unsafe.
    pass
