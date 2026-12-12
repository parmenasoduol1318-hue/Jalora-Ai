"""Persist opt-in browser sessions and owner-scoped evidence."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "v1ba_authenticated_browser_evidence"
down_revision: Union[str, Sequence[str], None] = "v1az_property_transaction_authorization"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "browser_session_states",
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("encrypted_state", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "browser_evidence",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column("task_id", sa.String(length=32), nullable=True),
        sa.Column("run_id", sa.String(length=32), nullable=True),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("page_title", sa.Text(), nullable=False),
        sa.Column("artifact_url", sa.Text(), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("extracted_data", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="captured"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_browser_evidence_user_id", "browser_evidence", ["user_id"])
    op.create_index("ix_browser_evidence_task_id", "browser_evidence", ["task_id"])
    op.create_index("ix_browser_evidence_run_id", "browser_evidence", ["run_id"])
    op.create_index("ix_browser_evidence_kind", "browser_evidence", ["kind"])
    op.create_index("ix_browser_evidence_created_at", "browser_evidence", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_browser_evidence_created_at", table_name="browser_evidence")
    op.drop_index("ix_browser_evidence_kind", table_name="browser_evidence")
    op.drop_index("ix_browser_evidence_run_id", table_name="browser_evidence")
    op.drop_index("ix_browser_evidence_task_id", table_name="browser_evidence")
    op.drop_index("ix_browser_evidence_user_id", table_name="browser_evidence")
    op.drop_table("browser_evidence")
    op.drop_table("browser_session_states")
