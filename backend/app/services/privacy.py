from __future__ import annotations

from datetime import date, datetime
import shutil
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models.user import User
from app.config import get_settings
from app.services.audit import redact


def _json_value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bytes):
        return {"type": "bytes", "length": len(value)}
    return value


def export_account(db: Session, user: User) -> dict[str, Any]:
    exported: dict[str, Any] = {
        "format": "jalora-account-export-v1",
        "account": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "prefs": redact(dict(user.prefs or {})),
            "created_at": _json_value(user.created_at),
        },
        "records": {},
    }

    for table_name, table in Base.metadata.tables.items():
        owner_column = table.c.get("user_id")
        if owner_column is None:
            continue
        rows = db.execute(
            select(table).where(owner_column == user.id)
        ).mappings().all()
        if rows:
            exported["records"][table_name] = [
                redact({
                    key: _json_value(value)
                    for key, value in dict(row).items()
                })
                for row in rows
            ]

    conversation_ids = [
        row.id for row in db.execute(
            select(Base.metadata.tables["conversations"].c.id).where(
                Base.metadata.tables["conversations"].c.user_id == user.id
            )
        )
    ]
    if conversation_ids:
        message_table = Base.metadata.tables["messages"]
        rows = db.execute(
            select(message_table).where(
                message_table.c.conversation_id.in_(conversation_ids)
            )
        ).mappings().all()
        exported["records"]["messages"] = [
            redact({
                key: _json_value(value)
                for key, value in dict(row).items()
            })
            for row in rows
        ]

    return exported


def delete_account(db: Session, user: User) -> None:
    conversation_ids = [
        row.id for row in db.execute(
            select(Base.metadata.tables["conversations"].c.id).where(
                Base.metadata.tables["conversations"].c.user_id == user.id
            )
        )
    ]
    if conversation_ids:
        db.execute(delete(Base.metadata.tables["messages"]).where(
            Base.metadata.tables["messages"].c.conversation_id.in_(conversation_ids)
        ))

    child_tables = (
        "document_chunks",
        "task_steps",
        "schedule_occurrences",
        "call_turns",
    )
    direct_parent_ids = {
        "document_chunks": ("documents", "document_id"),
        "task_steps": ("tasks", "task_id"),
        "schedule_occurrences": ("schedules", "schedule_id"),
        "call_turns": ("calls", "call_id"),
    }
    for child_name in child_tables:
        if child_name not in Base.metadata.tables:
            continue
        parent_name, parent_fk = direct_parent_ids[child_name]
        if parent_name not in Base.metadata.tables:
            continue
        parent = Base.metadata.tables[parent_name]
        if "user_id" not in parent.c:
            continue
        parent_ids = db.execute(
            select(parent.c.id).where(parent.c.user_id == user.id)
        ).scalars().all()
        if parent_ids:
            db.execute(delete(Base.metadata.tables[child_name]).where(
                Base.metadata.tables[child_name].c[parent_fk].in_(parent_ids)
            ))

    # Delete direct user-owned records first. Tables are added as Base.metadata
    # grows, so any new table with a user_id column is also covered.
    for table in Base.metadata.sorted_tables:
        if "user_id" not in table.c:
            continue
        db.execute(delete(table).where(table.c.user_id == user.id))

    db.delete(user)


def delete_account_files(user_id: str) -> None:
    """Remove only the user's configured local artifact roots."""
    settings = get_settings()
    roots = (
        settings.upload_dir / user_id,
        settings.outputs_dir / user_id,
        settings.workspaces_dir / user_id,
    )
    for root in roots:
        resolved = root.resolve()
        configured_parent = resolved.parent.resolve()
        if resolved.name != user_id:
            continue
        if configured_parent not in (
            settings.upload_dir.resolve(),
            settings.outputs_dir.resolve(),
            settings.workspaces_dir.resolve(),
        ):
            continue
        if resolved.is_dir():
            shutil.rmtree(resolved)
        elif resolved.is_file():
            resolved.unlink()
