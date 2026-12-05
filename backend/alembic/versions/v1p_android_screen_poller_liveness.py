"""Track Android screen-command polling separately from device heartbeats."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "v1p_android_screen_poller_liveness"
down_revision: Union[str, Sequence[str], None] = "v1o_conversation_language"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "device_connections",
        sa.Column("screen_poller_seen_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("device_connections", "screen_poller_seen_at")
