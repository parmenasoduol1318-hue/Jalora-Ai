"""Add persistent project collaboration, activity and versions."""

from collections.abc import Callable, Sequence

import sqlalchemy as sa

from alembic import context, op
from alembic.operations import BatchOperations

revision: str = "v1ay_continuous_idea_projects"
down_revision: str | Sequence[str] | None = "v1ax_real_estate_money_decimal"
branch_labels = None
depends_on = None


def _alter_tasks(operation: Callable[[BatchOperations], None]) -> None:
    connection = op.get_bind()
    if connection.dialect.name != "sqlite":
        with op.batch_alter_table("tasks") as batch:
            operation(batch)
        return

    try:
        with context.get_context().autocommit_block():
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            with op.batch_alter_table("tasks", recreate="always") as batch:
                operation(batch)
    finally:
        with context.get_context().autocommit_block():
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade() -> None:
    op.add_column(
        "idea_projects",
        sa.Column(
            "project_type",
            sa.String(length=32),
            server_default="general",
            nullable=False,
        ),
    )
    op.add_column(
        "idea_projects",
        sa.Column(
            "status", sa.String(length=32), server_default="idea", nullable=False
        ),
    )
    op.add_column(
        "idea_projects",
        sa.Column("objective", sa.Text(), server_default="", nullable=False),
    )
    op.add_column(
        "idea_projects",
        sa.Column("success_criteria", sa.JSON(), server_default="[]", nullable=False),
    )
    op.add_column(
        "idea_projects",
        sa.Column("resources", sa.JSON(), server_default="[]", nullable=False),
    )
    op.add_column(
        "idea_projects",
        sa.Column("current_milestone", sa.Text(), server_default="", nullable=False),
    )
    op.add_column(
        "idea_projects",
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_index(
        "ix_idea_projects_status", "idea_projects", ["status"], unique=False
    )
    def add_project_link(batch: BatchOperations) -> None:
        batch.add_column(
            sa.Column("idea_project_id", sa.String(length=32), nullable=True)
        )
        batch.create_foreign_key(
            "fk_tasks_idea_project_id_idea_projects",
            "idea_projects",
            ["idea_project_id"],
            ["id"],
        )
        batch.create_index(
            "ix_tasks_idea_project_id", ["idea_project_id"], unique=False
        )

    _alter_tasks(add_project_link)

    op.create_table(
        "idea_project_members",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("project_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column(
            "role", sa.String(length=16), server_default="editor", nullable=False
        ),
        sa.Column(
            "status", sa.String(length=16), server_default="active", nullable=False
        ),
        sa.Column("invited_by_user_id", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["idea_projects.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "user_id", name="uq_idea_project_member"),
    )
    op.create_index(
        "ix_idea_project_members_access",
        "idea_project_members",
        ["project_id", "status", "role"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_members_project_id",
        "idea_project_members",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_members_user_id",
        "idea_project_members",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_members_status",
        "idea_project_members",
        ["status"],
        unique=False,
    )

    op.create_table(
        "idea_project_invitations",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("project_id", sa.String(length=32), nullable=False),
        sa.Column("recipient_user_id", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column(
            "role", sa.String(length=16), server_default="editor", nullable=False
        ),
        sa.Column(
            "status", sa.String(length=16), server_default="pending", nullable=False
        ),
        sa.Column("invited_by_user_id", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("declined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["idea_projects.id"]),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id",
            "recipient_user_id",
            name="uq_idea_project_invitation_recipient",
        ),
    )
    op.create_index(
        "ix_idea_project_invitations_inbox",
        "idea_project_invitations",
        ["recipient_user_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_invitations_project_id",
        "idea_project_invitations",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_invitations_recipient_user_id",
        "idea_project_invitations",
        ["recipient_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_invitations_status",
        "idea_project_invitations",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_invitations_invited_by_user_id",
        "idea_project_invitations",
        ["invited_by_user_id"],
        unique=False,
    )

    op.create_table(
        "idea_project_events",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("project_id", sa.String(length=32), nullable=False),
        sa.Column("actor_user_id", sa.String(length=32), nullable=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("payload_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["idea_projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_idea_project_events_project_time",
        "idea_project_events",
        ["project_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_events_project_id",
        "idea_project_events",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_events_actor_user_id",
        "idea_project_events",
        ["actor_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_events_kind",
        "idea_project_events",
        ["kind"],
        unique=False,
    )

    op.create_table(
        "idea_project_versions",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("project_id", sa.String(length=32), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=255), server_default="", nullable=False),
        sa.Column("snapshot_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["project_id"], ["idea_projects.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "revision", name="uq_idea_project_version"),
    )
    op.create_index(
        "ix_idea_project_versions_project_id",
        "idea_project_versions",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        "ix_idea_project_versions_actor_user_id",
        "idea_project_versions",
        ["actor_user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_idea_project_versions_actor_user_id", table_name="idea_project_versions"
    )
    op.drop_index(
        "ix_idea_project_versions_project_id", table_name="idea_project_versions"
    )
    op.drop_table("idea_project_versions")
    op.drop_index("ix_idea_project_events_kind", table_name="idea_project_events")
    op.drop_index(
        "ix_idea_project_events_actor_user_id", table_name="idea_project_events"
    )
    op.drop_index("ix_idea_project_events_project_id", table_name="idea_project_events")
    op.drop_index(
        "ix_idea_project_events_project_time", table_name="idea_project_events"
    )
    op.drop_table("idea_project_events")
    op.drop_index(
        "ix_idea_project_invitations_invited_by_user_id",
        table_name="idea_project_invitations",
    )
    op.drop_index(
        "ix_idea_project_invitations_status", table_name="idea_project_invitations"
    )
    op.drop_index(
        "ix_idea_project_invitations_recipient_user_id",
        table_name="idea_project_invitations",
    )
    op.drop_index(
        "ix_idea_project_invitations_project_id", table_name="idea_project_invitations"
    )
    op.drop_index(
        "ix_idea_project_invitations_inbox", table_name="idea_project_invitations"
    )
    op.drop_table("idea_project_invitations")
    op.drop_index("ix_idea_project_members_status", table_name="idea_project_members")
    op.drop_index("ix_idea_project_members_user_id", table_name="idea_project_members")
    op.drop_index(
        "ix_idea_project_members_project_id", table_name="idea_project_members"
    )
    op.drop_index("ix_idea_project_members_access", table_name="idea_project_members")
    op.drop_table("idea_project_members")
    op.drop_index("ix_tasks_idea_project_id", table_name="tasks")
    def remove_project_link(batch: BatchOperations) -> None:
        batch.drop_constraint(
            "fk_tasks_idea_project_id_idea_projects", type_="foreignkey"
        )
        batch.drop_column("idea_project_id")

    _alter_tasks(remove_project_link)
    op.drop_index("ix_idea_projects_status", table_name="idea_projects")
    op.drop_column("idea_projects", "revision")
    op.drop_column("idea_projects", "current_milestone")
    op.drop_column("idea_projects", "resources")
    op.drop_column("idea_projects", "success_criteria")
    op.drop_column("idea_projects", "objective")
    op.drop_column("idea_projects", "status")
    op.drop_column("idea_projects", "project_type")
