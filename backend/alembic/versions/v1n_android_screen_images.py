"""Store one-time Android screenshot evidence for explicit inspections."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "v1n_android_screen_images"
down_revision: Union[str, Sequence[str], None] = "v1m_repair_android_worker_lease"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "device_screen_commands",
        sa.Column("screen_image_base64", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("device_screen_commands", "screen_image_base64")
