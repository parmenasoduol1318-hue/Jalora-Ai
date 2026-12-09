from __future__ import annotations

from datetime import timedelta, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.models.conversation import Conversation
from app.models.idea_project import (
    IdeaProject,
    IdeaProjectEvent,
    IdeaProjectInvitation,
    IdeaProjectMember,
    IdeaProjectVersion,
)
from app.models.task import Task
from app.models.user import User, utcnow
from app.services.idea_projects import (
    COMMENT_ROLES,
    EDIT_ROLES,
    MANAGE_ROLES,
    add_project_event,
    add_project_version,
    project_access,
    record_project_change,
)
from app.services.notifications import notify

router = APIRouter(prefix="/api/idea-projects", tags=["idea-projects"])

ProjectMilestone = Annotated[str, Field(max_length=1_000)]
RelatedRecordId = Annotated[str, Field(min_length=1, max_length=32)]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    brief: str = Field(default="", max_length=20_000)
    project_type: str = Field(default="general", min_length=1, max_length=32)
    status: Literal[
        "idea", "planning", "in_progress", "blocked", "completed", "on_hold"
    ] = "idea"
    objective: str = Field(default="", max_length=10_000)
    success_criteria: list[str] = Field(default_factory=list, max_length=100)
    resources: list[str] = Field(default_factory=list, max_length=100)
    current_milestone: str = Field(default="", max_length=1_000)
    goals: str = Field(default="", max_length=10_000)
    next_steps: str = Field(default="", max_length=10_000)
    notes: str = Field(default="", max_length=20_000)
    milestones: list[ProjectMilestone] = Field(default_factory=list, max_length=100)
    task_ids: list[RelatedRecordId] = Field(default_factory=list, max_length=100)
    conversation_ids: list[RelatedRecordId] = Field(
        default_factory=list, max_length=100
    )


class ProjectPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    brief: str | None = Field(default=None, max_length=20_000)
    project_type: str | None = Field(default=None, min_length=1, max_length=32)
    status: (
        Literal["idea", "planning", "in_progress", "blocked", "completed", "on_hold"]
        | None
    ) = None
    objective: str | None = Field(default=None, max_length=10_000)
    success_criteria: list[str] | None = Field(default=None, max_length=100)
    resources: list[str] | None = Field(default=None, max_length=100)
    current_milestone: str | None = Field(default=None, max_length=1_000)
    goals: str | None = Field(default=None, max_length=10_000)
    next_steps: str | None = Field(default=None, max_length=10_000)
    notes: str | None = Field(default=None, max_length=20_000)
    milestones: list[ProjectMilestone] | None = Field(default=None, max_length=100)
    task_ids: list[RelatedRecordId] | None = Field(default=None, max_length=100)
    conversation_ids: list[RelatedRecordId] | None = Field(default=None, max_length=100)


class ProjectInvite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)
    role: Literal["admin", "editor", "reviewer", "viewer"] = "editor"


class MemberRolePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["admin", "editor", "reviewer", "viewer"]


class ProjectComment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=20_000)


class ProjectRestore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1)


class ProjectArchive(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int | None = Field(default=None, ge=1)


def _view(
    project: IdeaProject, role: str = "owner", db: Session | None = None
) -> dict[str, Any]:
    task_ids = project.task_ids or []
    conversation_ids = project.conversation_ids or []
    if role != "owner":
        task_ids = (
            db.scalars(
                select(Task.id).where(
                    or_(
                        Task.idea_project_id == project.id,
                        and_(
                            Task.idea_project_id.is_(None),
                            Task.user_id == project.owner_id,
                            Task.id.in_(project.task_ids or []),
                        ),
                    )
                )
            ).all()
            if db is not None
            else []
        )
        conversation_ids = []
    return {
        "id": project.id,
        "title": project.title,
        "brief": project.brief,
        "project_type": project.project_type,
        "status": project.status,
        "objective": project.objective,
        "success_criteria": project.success_criteria or [],
        "resources": project.resources or [],
        "current_milestone": project.current_milestone,
        "goals": project.goals,
        "next_steps": project.next_steps,
        "notes": project.notes,
        "milestones": project.milestones or [],
        "task_ids": task_ids,
        "conversation_ids": conversation_ids,
        "archived": project.archived_at is not None,
        "revision": project.revision,
        "role": role,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
    }


def _require_role(role: str, allowed_roles: set[str]) -> None:
    if role not in allowed_roles:
        raise ForbiddenError("You do not have permission to change this project.")


def _user_label(user: User | None) -> str:
    if user is None:
        return "Former member"
    return user.name.strip() or user.email


def _validate_links(
    db: Session,
    owner_id: str,
    task_ids: list[str] | None,
    conversation_ids: list[str] | None,
    project_id: str | None = None,
) -> None:
    if task_ids is not None:
        if any(len(item) > 32 for item in task_ids):
            raise BadRequestError("Related task IDs are invalid.")
        owned_tasks = (
            db.scalars(
                select(Task).where(
                    Task.user_id == owner_id,
                    Task.id.in_(task_ids),
                )
            ).all()
            if task_ids
            else []
        )
        if {task.id for task in owned_tasks} != set(task_ids):
            raise BadRequestError("Related tasks must belong to this account.")
        if any(task.idea_project_id not in (None, project_id) for task in owned_tasks):
            raise BadRequestError("A task can belong to only one idea project.")
    if conversation_ids is not None:
        if any(len(item) > 32 for item in conversation_ids):
            raise BadRequestError("Related conversation IDs are invalid.")
        owned_conversations = (
            set(
                db.scalars(
                    select(Conversation.id).where(
                        Conversation.user_id == owner_id,
                        Conversation.id.in_(conversation_ids),
                    )
                ).all()
            )
            if conversation_ids
            else set()
        )
        if owned_conversations != set(conversation_ids):
            raise BadRequestError("Related conversations must belong to this account.")
        if conversation_ids:
            project_stmt = select(IdeaProject).where(IdeaProject.owner_id == owner_id)
            if project_id:
                project_stmt = project_stmt.where(IdeaProject.id != project_id)
            other_projects = db.scalars(project_stmt).all()
            linked_elsewhere = {
                conversation_id
                for project in other_projects
                for conversation_id in (project.conversation_ids or [])
            }
            if linked_elsewhere.intersection(conversation_ids):
                raise BadRequestError(
                    "A conversation can be linked to only one idea project."
                )


@router.get("")
def list_projects(
    include_archived: bool = Query(default=False),
    search: str = Query(default="", max_length=255),
    status: str | None = Query(default=None, max_length=32),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = (
        select(IdeaProject, IdeaProjectMember.role)
        .outerjoin(
            IdeaProjectMember,
            (IdeaProjectMember.project_id == IdeaProject.id)
            & (IdeaProjectMember.user_id == user.id)
            & (IdeaProjectMember.status == "active"),
        )
        .where(
            or_(
                IdeaProject.owner_id == user.id,
                IdeaProjectMember.user_id == user.id,
            )
        )
    )
    if not include_archived:
        stmt = stmt.where(IdeaProject.archived_at.is_(None))
    normalized_search = search.strip().lower()
    if normalized_search:
        pattern = f"%{normalized_search}%"
        stmt = stmt.where(
            or_(
                func.lower(IdeaProject.title).like(pattern),
                func.lower(IdeaProject.brief).like(pattern),
                func.lower(IdeaProject.objective).like(pattern),
            )
        )
    if status:
        stmt = stmt.where(IdeaProject.status == status)
    rows = db.execute(stmt.distinct().order_by(IdeaProject.updated_at.desc())).all()
    return [
        _view(project, "owner" if project.owner_id == user.id else role or "viewer", db)
        for project, role in rows
    ]


@router.post("", status_code=201)
def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    values = payload.model_dump()
    values["title"] = values["title"].strip()
    if not values["title"]:
        raise BadRequestError("A project title is required.")
    _validate_links(db, user.id, values["task_ids"], values["conversation_ids"])
    project = IdeaProject(owner_id=user.id, **values)
    db.add(project)
    db.flush()
    for task in db.scalars(select(Task).where(Task.id.in_(values["task_ids"]))).all():
        if task.idea_project_id is None:
            task.idea_project_id = project.id
    add_project_version(db, project, user.id, label="Created project")
    add_project_event(
        db,
        project.id,
        "project_created",
        actor_user_id=user.id,
        payload={"title": project.title},
    )
    db.commit()
    db.refresh(project)
    return _view(project)


@router.get("/invitations")
def list_project_invitations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    invitations = db.scalars(
        select(IdeaProjectInvitation)
        .where(
            IdeaProjectInvitation.recipient_user_id == user.id,
            IdeaProjectInvitation.status == "pending",
        )
        .order_by(IdeaProjectInvitation.created_at.desc())
    ).all()
    result: list[dict[str, Any]] = []
    for invitation in invitations:
        project = db.get(IdeaProject, invitation.project_id)
        inviter = db.get(User, invitation.invited_by_user_id)
        if project is None:
            continue
        result.append(
            {
                "id": invitation.id,
                "project_id": project.id,
                "project_title": project.title,
                "invited_by": _user_label(inviter),
                "role": invitation.role,
                "status": invitation.status,
                "expires_at": invitation.expires_at,
                "created_at": invitation.created_at,
            }
        )
    return result


@router.get("/{project_id}")
def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project, role = project_access(db, user.id, project_id)
    return _view(project, role, db)


@router.patch("/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project, role = project_access(db, user.id, project_id)
    _require_role(role, EDIT_ROLES)
    values = payload.model_dump(exclude_unset=True)
    expected_revision = values.pop("expected_revision", None)
    expected_revision = expected_revision or project.revision
    if expected_revision != project.revision:
        raise ConflictError(
            "This project changed since you opened it. Reload before saving.",
            "PROJECT_REVISION_CONFLICT",
        )
    if any(value is None for value in values.values()):
        raise BadRequestError(
            "Project fields cannot be null; use an empty value to clear them."
        )
    if role != "owner":
        values.pop("task_ids", None)
        values.pop("conversation_ids", None)
    if "title" in values:
        values["title"] = values["title"].strip()
        if not values["title"]:
            raise BadRequestError("A project title is required.")
    _validate_links(
        db,
        user.id,
        values.get("task_ids"),
        values.get("conversation_ids"),
        project.id,
    )
    if "task_ids" in values:
        for task in db.scalars(
            select(Task).where(Task.id.in_(values["task_ids"]))
        ).all():
            if task.idea_project_id is None:
                task.idea_project_id = project.id
    values["revision"] = expected_revision + 1
    values["updated_at"] = utcnow()
    result = db.execute(
        update(IdeaProject)
        .where(
            IdeaProject.id == project.id,
            IdeaProject.revision == expected_revision,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise ConflictError(
            "This project changed while you were saving. Reload before trying again.",
            "PROJECT_REVISION_CONFLICT",
        )
    db.expire(project)
    db.refresh(project)
    record_project_change(
        db,
        project,
        user.id,
        kind="project_updated",
        label=f"Updated revision {project.revision}",
        payload={
            "fields": sorted(
                key for key in values if key not in {"revision", "updated_at"}
            )
        },
    )
    db.commit()
    db.refresh(project)
    return _view(project, role, db)


@router.post("/{project_id}/archive")
def archive_project(
    project_id: str,
    payload: ProjectArchive | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project, role = project_access(db, user.id, project_id)
    _require_role(role, MANAGE_ROLES)
    if project.archived_at is None:
        expected = payload.expected_revision if payload else None
        if expected is not None and expected != project.revision:
            raise ConflictError(
                "This project changed since you opened it. Reload before archiving.",
                "PROJECT_REVISION_CONFLICT",
            )
        expected = expected or project.revision
        result = db.execute(
            update(IdeaProject)
            .where(
                IdeaProject.id == project.id,
                IdeaProject.revision == expected,
                IdeaProject.archived_at.is_(None),
            )
            .values(
                archived_at=utcnow(),
                revision=expected + 1,
                updated_at=utcnow(),
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.rollback()
            raise ConflictError(
                "This project changed while you were archiving it. Reload and retry.",
                "PROJECT_REVISION_CONFLICT",
            )
        db.expire(project)
        db.refresh(project)
        record_project_change(
            db, project, user.id, kind="project_archived", label="Archived project"
        )
        db.commit()
        db.refresh(project)
    return _view(project, role, db)


@router.post("/{project_id}/reopen")
def reopen_project(
    project_id: str,
    payload: ProjectArchive | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project, role = project_access(db, user.id, project_id)
    _require_role(role, MANAGE_ROLES)
    if project.archived_at is not None:
        expected = payload.expected_revision if payload else None
        if expected is not None and expected != project.revision:
            raise ConflictError(
                "This project changed since you opened it. Reload before reopening.",
                "PROJECT_REVISION_CONFLICT",
            )
        expected = expected or project.revision
        result = db.execute(
            update(IdeaProject)
            .where(
                IdeaProject.id == project.id,
                IdeaProject.revision == expected,
                IdeaProject.archived_at.is_not(None),
            )
            .values(
                archived_at=None,
                revision=expected + 1,
                updated_at=utcnow(),
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.rollback()
            raise ConflictError(
                "This project changed while you were reopening it. Reload and retry.",
                "PROJECT_REVISION_CONFLICT",
            )
        db.expire(project)
        db.refresh(project)
        record_project_change(
            db, project, user.id, kind="project_reopened", label="Reopened project"
        )
        db.commit()
        db.refresh(project)
    return _view(project, role, db)


@router.post("/{project_id}/invitations", status_code=201)
def invite_project_member(
    project_id: str,
    payload: ProjectInvite,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project, role = project_access(db, user.id, project_id)
    _require_role(role, MANAGE_ROLES)
    email = payload.email.strip().lower()
    invitee = db.scalar(select(User).where(func.lower(User.email) == email))
    if invitee is None:
        raise BadRequestError(
            "The invitee must have a Jalora account before they can be invited."
        )
    if invitee.id == project.owner_id:
        raise BadRequestError("The project owner is already a member.")
    if payload.role == "admin" and role != "owner":
        raise ForbiddenError("Only the project owner can grant the admin role.")
    active_member = db.scalar(
        select(IdeaProjectMember).where(
            IdeaProjectMember.project_id == project_id,
            IdeaProjectMember.user_id == invitee.id,
            IdeaProjectMember.status == "active",
        )
    )
    if active_member is not None:
        raise ConflictError("This user is already a project member.")
    now = utcnow()
    invitation = db.scalar(
        select(IdeaProjectInvitation).where(
            IdeaProjectInvitation.project_id == project_id,
            IdeaProjectInvitation.recipient_user_id == invitee.id,
        )
    )
    if invitation is None:
        invitation = IdeaProjectInvitation(
            project_id=project_id,
            recipient_user_id=invitee.id,
            email=invitee.email,
            role=payload.role,
            invited_by_user_id=user.id,
            expires_at=now + timedelta(days=30),
        )
        db.add(invitation)
    else:
        invitation.email = invitee.email
        invitation.role = payload.role
        invitation.status = "pending"
        invitation.invited_by_user_id = user.id
        invitation.expires_at = now + timedelta(days=30)
        invitation.accepted_at = None
        invitation.declined_at = None
        invitation.revoked_at = None
        invitation.updated_at = now
    add_project_event(
        db,
        project_id,
        "member_invited",
        actor_user_id=user.id,
        payload={"email": invitee.email, "role": payload.role},
    )
    notify(
        db,
        user_id=invitee.id,
        text=f"{user.name or user.email} invited you to collaborate on {project.title}.",
        kind="project_invitation",
        link=f"idea-project:{project.id}",
    )
    db.commit()
    db.refresh(invitation)
    return {
        "id": invitation.id,
        "email": invitation.email,
        "role": invitation.role,
        "status": invitation.status,
        "expires_at": invitation.expires_at,
    }


@router.post("/invitations/{invitation_id}/accept")
def accept_project_invitation(
    invitation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    invitation = db.get(IdeaProjectInvitation, invitation_id)
    if invitation is None or invitation.recipient_user_id != user.id:
        raise NotFoundError("Invitation not found.")
    if invitation.status != "pending":
        raise ConflictError("This invitation is no longer pending.")
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utcnow():
        invitation.status = "expired"
        invitation.updated_at = utcnow()
        db.commit()
        raise ConflictError("This invitation has expired.")
    project = db.get(IdeaProject, invitation.project_id)
    if project is None:
        raise NotFoundError("The invited project no longer exists.")
    member = db.scalar(
        select(IdeaProjectMember).where(
            IdeaProjectMember.project_id == project.id,
            IdeaProjectMember.user_id == user.id,
        )
    )
    now = utcnow()
    if member is None:
        member = IdeaProjectMember(
            project_id=project.id,
            user_id=user.id,
            role=invitation.role,
            invited_by_user_id=invitation.invited_by_user_id,
            created_at=now,
            updated_at=now,
        )
        db.add(member)
    else:
        member.role = invitation.role
        member.status = "active"
        member.invited_by_user_id = invitation.invited_by_user_id
        member.updated_at = now
        member.removed_at = None
    invitation.status = "accepted"
    invitation.accepted_at = now
    invitation.updated_at = now
    add_project_event(
        db,
        project.id,
        "member_joined",
        actor_user_id=user.id,
        payload={"role": invitation.role},
    )
    notify(
        db,
        user_id=project.owner_id,
        text=f"{user.name or user.email} joined {project.title}.",
        kind="project_member",
        link=f"idea-project:{project.id}",
    )
    db.commit()
    return _view(project, invitation.role, db)


@router.post("/invitations/{invitation_id}/decline")
def decline_project_invitation(
    invitation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    invitation = db.get(IdeaProjectInvitation, invitation_id)
    if invitation is None or invitation.recipient_user_id != user.id:
        raise NotFoundError("Invitation not found.")
    if invitation.status != "pending":
        raise ConflictError("This invitation is no longer pending.")
    invitation.status = "declined"
    invitation.declined_at = utcnow()
    invitation.updated_at = utcnow()
    add_project_event(
        db,
        invitation.project_id,
        "invitation_declined",
        actor_user_id=user.id,
        payload={},
    )
    db.commit()
    return {"status": invitation.status}


@router.get("/{project_id}/members")
def list_project_members(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    project, _ = project_access(db, user.id, project_id)
    owner = db.get(User, project.owner_id)
    members = db.scalars(
        select(IdeaProjectMember).where(
            IdeaProjectMember.project_id == project_id,
            IdeaProjectMember.status == "active",
        )
    ).all()
    rows = [
        {
            "user_id": project.owner_id,
            "name": _user_label(owner),
            "role": "owner",
            "is_owner": True,
        }
    ]
    for member in members:
        member_user = db.get(User, member.user_id)
        rows.append(
            {
                "user_id": member.user_id,
                "name": _user_label(member_user),
                "role": member.role,
                "is_owner": False,
            }
        )
    return rows


@router.get("/{project_id}/tasks")
def list_project_tasks(
    project_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    project, _ = project_access(db, user.id, project_id)
    task_scope = or_(
        Task.idea_project_id == project.id,
        and_(
            Task.idea_project_id.is_(None),
            Task.user_id == project.owner_id,
            Task.id.in_(project.task_ids or []),
        ),
    )
    rows = db.execute(
        select(Task, User)
        .join(User, Task.user_id == User.id)
        .where(task_scope)
        .order_by(Task.updated_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": task.id,
            "goal": task.goal,
            "status": task.status,
            "progress": task.progress,
            "result": (task.result or "")[:20_000],
            "owner": _user_label(owner),
            "is_mine": task.user_id == user.id,
            "created_at": task.created_at,
            "updated_at": task.updated_at,
            "completed_at": task.completed_at,
        }
        for task, owner in rows
    ]


@router.patch("/{project_id}/members/{member_user_id}")
def change_project_member_role(
    project_id: str,
    member_user_id: str,
    payload: MemberRolePatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project, role = project_access(db, user.id, project_id)
    _require_role(role, MANAGE_ROLES)
    if member_user_id == project.owner_id:
        raise BadRequestError("The project owner's role cannot be changed.")
    if payload.role == "admin" and role != "owner":
        raise ForbiddenError("Only the project owner can grant the admin role.")
    member = db.scalar(
        select(IdeaProjectMember).where(
            IdeaProjectMember.project_id == project_id,
            IdeaProjectMember.user_id == member_user_id,
            IdeaProjectMember.status == "active",
        )
    )
    if member is None:
        raise NotFoundError("Project member not found.")
    if role == "admin" and member.role == "admin" and payload.role != "admin":
        raise ForbiddenError("Only the project owner can change another admin's role.")
    member.role = payload.role
    member.updated_at = utcnow()
    add_project_event(
        db,
        project_id,
        "member_role_changed",
        actor_user_id=user.id,
        payload={"member_user_id": member_user_id, "role": payload.role},
    )
    db.commit()
    return {"user_id": member.user_id, "role": member.role}


@router.delete("/{project_id}/members/{member_user_id}")
def remove_project_member(
    project_id: str,
    member_user_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    project, role = project_access(db, user.id, project_id)
    _require_role(role, MANAGE_ROLES)
    if member_user_id == project.owner_id:
        raise BadRequestError("The project owner cannot be removed.")
    member = db.scalar(
        select(IdeaProjectMember).where(
            IdeaProjectMember.project_id == project_id,
            IdeaProjectMember.user_id == member_user_id,
            IdeaProjectMember.status == "active",
        )
    )
    if member is None:
        raise NotFoundError("Project member not found.")
    if role == "admin" and member.role == "admin":
        raise ForbiddenError("Only the project owner can remove another admin.")
    member.status = "removed"
    member.removed_at = utcnow()
    member.updated_at = utcnow()
    add_project_event(
        db,
        project_id,
        "member_removed",
        actor_user_id=user.id,
        payload={"member_user_id": member_user_id},
    )
    db.commit()
    return {"status": "removed"}


@router.get("/{project_id}/history")
def list_project_history(
    project_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    project_access(db, user.id, project_id)
    rows = db.execute(
        select(IdeaProjectEvent, User)
        .outerjoin(User, IdeaProjectEvent.actor_user_id == User.id)
        .where(IdeaProjectEvent.project_id == project_id)
        .order_by(IdeaProjectEvent.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": event.id,
            "kind": event.kind,
            "actor": _user_label(actor),
            "payload": event.payload_json or {},
            "created_at": event.created_at,
        }
        for event, actor in rows
    ]


@router.post("/{project_id}/comments", status_code=201)
def add_project_comment(
    project_id: str,
    payload: ProjectComment,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project, role = project_access(db, user.id, project_id)
    _require_role(role, COMMENT_ROLES)
    content = payload.content.strip()
    if not content:
        raise BadRequestError("A comment cannot be empty.")
    event = add_project_event(
        db,
        project_id,
        "comment",
        actor_user_id=user.id,
        payload={"content": content},
    )
    project.updated_at = utcnow()
    db.commit()
    return {
        "id": event.id,
        "kind": event.kind,
        "actor": _user_label(user),
        "payload": event.payload_json,
        "created_at": event.created_at,
    }


@router.get("/{project_id}/versions")
def list_project_versions(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    project_access(db, user.id, project_id)
    rows = db.execute(
        select(IdeaProjectVersion, User)
        .join(User, IdeaProjectVersion.actor_user_id == User.id)
        .where(IdeaProjectVersion.project_id == project_id)
        .order_by(IdeaProjectVersion.revision.desc())
    ).all()
    return [
        {
            "id": version.id,
            "revision": version.revision,
            "label": version.label,
            "snapshot": version.snapshot_json,
            "actor": _user_label(actor),
            "created_at": version.created_at,
        }
        for version, actor in rows
    ]


@router.post("/{project_id}/versions/{version_id}/restore")
def restore_project_version(
    project_id: str,
    version_id: str,
    payload: ProjectRestore,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project, role = project_access(db, user.id, project_id)
    _require_role(role, EDIT_ROLES)
    if payload.expected_revision != project.revision:
        raise ConflictError(
            "This project changed since you opened it. Reload before restoring.",
            "PROJECT_REVISION_CONFLICT",
        )
    version = db.scalar(
        select(IdeaProjectVersion).where(
            IdeaProjectVersion.id == version_id,
            IdeaProjectVersion.project_id == project_id,
        )
    )
    if version is None:
        raise NotFoundError("Project version not found.")
    snapshot = version.snapshot_json
    permitted_fields = {
        "title",
        "brief",
        "project_type",
        "status",
        "objective",
        "success_criteria",
        "resources",
        "current_milestone",
        "goals",
        "next_steps",
        "notes",
        "milestones",
    }
    restored = {
        key: value for key, value in snapshot.items() if key in permitted_fields
    }
    new_revision = project.revision + 1
    result = db.execute(
        update(IdeaProject)
        .where(
            IdeaProject.id == project_id,
            IdeaProject.revision == payload.expected_revision,
        )
        .values(**restored, revision=new_revision, updated_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise ConflictError(
            "This project changed while restoring the version. Reload and retry.",
            "PROJECT_REVISION_CONFLICT",
        )
    db.expire(project)
    db.refresh(project)
    record_project_change(
        db,
        project,
        user.id,
        kind="project_version_restored",
        label=f"Restored revision {version.revision}",
        payload={"restored_revision": version.revision},
    )
    db.commit()
    db.refresh(project)
    return _view(project, role, db)
