"""Join the document metadata and device command polling migration branches."""

from typing import Sequence


revision = "v1aw_merge_doc_device"
down_revision: str | Sequence[str] | None = (
    "v1av_document_metadata",
    "v1m_device_command_poll_health",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
