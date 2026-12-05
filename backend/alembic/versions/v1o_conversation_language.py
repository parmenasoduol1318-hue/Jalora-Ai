"""Persist a response language override for each conversation."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "v1o_conversation_language"
down_revision: Union[str, Sequence[str], None] = "v1n_android_screen_images"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("locale_override", sa.String(length=8), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("conversations", "locale_override")
