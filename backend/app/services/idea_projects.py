"""Authorization and append-only history helpers for idea projects."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.models.idea_project import (
    IdeaProject,
    IdeaProjectEvent,
    IdeaProjectMember,
    IdeaProjectVersion,
)
from app.models.user import utcnow

PROJECT_ROLES = {"admin", "editor", "reviewer", "viewer"}
EDIT_ROLES = {"owner", "admin", "editor"}
COMMENT_ROLES = {"owner", "admin", "editor", "reviewer"}
MANAGE_ROLES = {"owner", "admin"}


def project_access(
    db: Session,
    user_id: str,
    project_id: str,
) -> tuple[IdeaProject, str]:
    project = db.get(IdeaProject, project_id)
    if project is None:
        raise NotFoundError("Idea project not found.")
    if project.owner_id == user_id:
        return project, "owner"
    member = db.scalar(
        select(IdeaProjectMember).where(
            IdeaProjectMember.project_id == project_id,
            IdeaProjectMember.user_id == user_id,
            IdeaProjectMember.status == "active",
        )
    )
    if member is None:
        raise NotFoundError("Idea project not found.")
    return project, member.role


def active_project_user_ids(db: Session, project: IdeaProject) -> set[str]:
    member_ids = db.scalars(
        select(IdeaProjectMember.user_id).where(
            IdeaProjectMember.project_id == project.id,
            IdeaProjectMember.status == "active",
        )
    ).all()
    return {project.owner_id, *member_ids}


def project_snapshot(project: IdeaProject) -> dict[str, Any]:
    return {
        "title": project.title,
        "brief": project.brief,
        "project_type": project.project_type,
        "status": project.status,
        "objective": project.objective,
        "success_criteria": list(project.success_criteria or []),
        "resources": list(project.resources or []),
        "current_milestone": project.current_milestone,
        "goals": project.goals,
        "next_steps": project.next_steps,
        "notes": project.notes,
        "milestones": list(project.milestones or []),
    }


def add_project_version(
    db: Session,
    project: IdeaProject,
    actor_user_id: str,
    *,
    label: str = "",
) -> IdeaProjectVersion:
    version = IdeaProjectVersion(
        project_id=project.id,
        revision=project.revision,
        actor_user_id=actor_user_id,
        label=label[:255],
        snapshot_json=project_snapshot(project),
    )
    db.add(version)
    db.flush()
    return version


def add_project_event(
    db: Session,
    project_id: str,
    kind: str,
    *,
    actor_user_id: str | None,
    payload: dict[str, Any] | None = None,
) -> IdeaProjectEvent:
    event = IdeaProjectEvent(
        project_id=project_id,
        actor_user_id=actor_user_id,
        kind=kind[:32],
        payload_json=payload or {},
    )
    db.add(event)
    db.flush()
    return event


def record_project_change(
    db: Session,
    project: IdeaProject,
    actor_user_id: str,
    *,
    kind: str,
    label: str,
    payload: dict[str, Any] | None = None,
) -> None:
    add_project_version(db, project, actor_user_id, label=label)
    add_project_event(
        db, project.id, kind, actor_user_id=actor_user_id, payload=payload
    )
    project.updated_at = utcnow()
