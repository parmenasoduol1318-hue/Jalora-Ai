"""Reconcile schedule schema on databases already stamped at v1i."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect


revision = "v1j_schedule_schema_reconcile"
down_revision = "v1i_schedule_occurrence_lifecycle"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    inspector = inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return set()
    return {column["name"] for column in inspector.get_columns(table_name)}


def upgrade() -> None:
    if bool(getattr(op.get_context(), "as_sql", False)):
        op.add_column(
            "schedules",
            sa.Column("schedule_expression", sa.String(200), nullable=False, server_default=""),
        )
        op.add_column(
            "notifications",
            sa.Column("occurrence_id", sa.String(32), nullable=True),
        )
        op.add_column(
            "schedule_occurrences",
            sa.Column("user_id", sa.String(32), nullable=False, server_default=""),
        )
        op.add_column(
            "schedule_occurrences",
            sa.Column("task_template", sa.Text(), nullable=False, server_default=""),
        )
        op.add_column(
            "schedule_occurrences",
            sa.Column("notify_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.create_index(
            "ix_schedule_occurrences_user_id",
            "schedule_occurrences",
            ["user_id"],
        )
        with op.batch_alter_table("notifications") as batch_op:
            batch_op.create_unique_constraint(
                "uq_notifications_occurrence_id",
                ["occurrence_id"],
            )
        return
    if "schedule_expression" not in _columns("schedules"):
        op.add_column(
            "schedules",
            sa.Column(
                "schedule_expression",
                sa.String(200),
                nullable=False,
                server_default="",
            ),
        )

    if "occurrence_id" not in _columns("notifications"):
        op.add_column(
            "notifications",
            sa.Column("occurrence_id", sa.String(32), nullable=True),
        )

    occurrence_columns = _columns("schedule_occurrences")
    if not occurrence_columns:
        raise RuntimeError(
            "Cannot reconcile schedule occurrence schema: "
            "schedule_occurrences table is missing."
        )

    occurrence_table = sa.table(
        "schedule_occurrences",
        sa.column("schedule_id", sa.String(32)),
        *[
            sa.column(name, column_type)
            for name, column_type in (
                ("user_id", sa.String(32)),
                ("task_template", sa.Text()),
                ("notify_only", sa.Boolean()),
            )
            if name not in occurrence_columns
        ],
    )
    schedule_table = sa.table(
        "schedules",
        sa.column("id", sa.String(32)),
        sa.column("user_id", sa.String(32)),
        sa.column("task_template", sa.Text()),
        sa.column("notify_only", sa.Boolean()),
    )
    added_columns: set[str] = set()
    for name, column_type, default in (
        ("user_id", sa.String(32), ""),
        ("task_template", sa.Text(), ""),
        ("notify_only", sa.Boolean(), sa.false()),
    ):
        if name in occurrence_columns:
            continue
        op.add_column(
            "schedule_occurrences",
            sa.Column(name, column_type, nullable=False, server_default=default),
        )
        added_columns.add(name)

    if added_columns:
        values = {}
        if "user_id" in added_columns:
            values["user_id"] = sa.func.coalesce(
                sa.select(schedule_table.c.user_id)
                .where(schedule_table.c.id == occurrence_table.c.schedule_id)
                .scalar_subquery(),
                "",
            )
        if "task_template" in added_columns:
            values["task_template"] = sa.func.coalesce(
                sa.select(schedule_table.c.task_template)
                .where(schedule_table.c.id == occurrence_table.c.schedule_id)
                .scalar_subquery(),
                "",
            )
        if "notify_only" in added_columns:
            values["notify_only"] = sa.func.coalesce(
                sa.select(schedule_table.c.notify_only)
                .where(schedule_table.c.id == occurrence_table.c.schedule_id)
                .scalar_subquery(),
                sa.false(),
            )
        op.execute(sa.update(occurrence_table).values(**values))

    inspector = inspect(op.get_bind())
    indexes = {index["name"] for index in inspector.get_indexes("schedule_occurrences")}
    if "ix_schedule_occurrences_user_id" not in indexes:
        op.create_index(
            "ix_schedule_occurrences_user_id",
            "schedule_occurrences",
            ["user_id"],
        )

    inspector = inspect(op.get_bind())
    unique_occurrence_id = any(
        constraint.get("column_names") == ["occurrence_id"]
        for constraint in inspector.get_unique_constraints("notifications")
    ) or any(
        index.get("unique")
        and index.get("column_names") == ["occurrence_id"]
        for index in inspector.get_indexes("notifications")
    )
    if not unique_occurrence_id:
        duplicate = op.get_bind().execute(
            sa.text(
                "SELECT occurrence_id FROM notifications "
                "WHERE occurrence_id IS NOT NULL "
                "GROUP BY occurrence_id HAVING COUNT(*) > 1 LIMIT 1"
            )
        ).first()
        if duplicate:
            raise RuntimeError(
                "Cannot add the notification occurrence uniqueness constraint: "
                "duplicate occurrence IDs exist."
            )
        with op.batch_alter_table("notifications") as batch_op:
            batch_op.create_unique_constraint(
                "uq_notifications_occurrence_id",
                ["occurrence_id"],
            )


def downgrade() -> None:
    # Keep reconciled columns on downgrade to avoid dropping existing data.
    pass
