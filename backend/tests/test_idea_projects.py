from __future__ import annotations

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.conversation import Conversation
from app.models.idea_project import IdeaProject
from app.models.task import Task


def _register(client, email: str):
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "IdeaPass123!", "name": "Idea owner"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_idea_project_crud_archive_and_relogin_persistence(client):
    email = "idea-crud@test.com"
    headers = _register(client, email)
    created = client.post(
        "/api/idea-projects",
        headers=headers,
        json={
            "title": "Community garden",
            "brief": "A shared place to grow food.",
            "goals": "Recruit neighbors",
            "next_steps": "Find a location",
            "notes": "Talk to the library",
            "milestones": ["Confirm site", "Start first beds"],
        },
    )
    assert created.status_code == 201, created.text
    project = created.json()
    project_id = project["id"]
    assert project["milestones"] == ["Confirm site", "Start first beds"]
    assert project["archived"] is False

    updated = client.patch(
        f"/api/idea-projects/{project_id}",
        headers=headers,
        json={"next_steps": "Ask the city about permits", "milestones": []},
    )
    assert updated.status_code == 200
    assert updated.json()["next_steps"] == "Ask the city about permits"
    assert updated.json()["milestones"] == []

    archived = client.post(f"/api/idea-projects/{project_id}/archive", headers=headers)
    assert archived.status_code == 200
    assert archived.json()["archived"] is True
    assert client.get("/api/idea-projects", headers=headers).json() == []
    assert (
        client.get("/api/idea-projects?include_archived=true", headers=headers).json()[
            0
        ]["id"]
        == project_id
    )

    reopened = client.post(f"/api/idea-projects/{project_id}/reopen", headers=headers)
    assert reopened.status_code == 200
    assert reopened.json()["archived"] is False

    relogin = client.post(
        "/api/auth/login",
        json={"email": email, "password": "IdeaPass123!"},
    )
    assert relogin.status_code == 200
    relogin_headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    persisted = client.get(f"/api/idea-projects/{project_id}", headers=relogin_headers)
    assert persisted.status_code == 200
    assert persisted.json()["brief"] == "A shared place to grow food."
    assert persisted.json()["next_steps"] == "Ask the city about permits"


def test_idea_projects_are_owner_scoped_and_links_must_be_owned(client):
    owner_headers = _register(client, "idea-owner@test.com")
    other_headers = _register(client, "idea-other@test.com")
    conversation_response = client.post(
        "/api/conversations", headers=owner_headers, json={"title": "Research chat"}
    )
    assert conversation_response.status_code == 201, conversation_response.text
    conversation_id = conversation_response.json()["id"]

    with SessionLocal() as db:
        owner_id = db.scalar(
            select(Conversation.user_id).where(Conversation.id == conversation_id)
        )
        task = Task(user_id=owner_id, goal="Confirm local demand", status="completed")
        db.add(task)
        db.commit()
        task_id = task.id

    created = client.post(
        "/api/idea-projects",
        headers=owner_headers,
        json={
            "title": "Market research",
            "task_ids": [task_id],
            "conversation_ids": [conversation_id],
        },
    )
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]
    assert created.json()["task_ids"] == [task_id]
    assert created.json()["conversation_ids"] == [conversation_id]

    assert client.get("/api/idea-projects", headers=other_headers).json() == []
    assert (
        client.get(
            f"/api/idea-projects/{project_id}", headers=other_headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/idea-projects/{project_id}",
            headers=other_headers,
            json={"title": "Stolen"},
        ).status_code
        == 404
    )

    other_conversation = client.post(
        "/api/conversations", headers=other_headers, json={"title": "Private chat"}
    ).json()
    rejected = client.patch(
        f"/api/idea-projects/{project_id}",
        headers=owner_headers,
        json={"conversation_ids": [other_conversation["id"]]},
    )
    assert rejected.status_code == 400
    assert (
        client.post(
            "/api/idea-projects",
            headers=owner_headers,
            json={"title": "Invalid link", "task_ids": [task_id, "not-owned"]},
        ).status_code
        == 400
    )


def test_conversation_can_only_belong_to_one_idea_project(client):
    headers = _register(client, "idea-single-project@test.com")
    conversation = client.post(
        "/api/conversations", headers=headers, json={"title": "Project chat"}
    ).json()
    first = client.post(
        "/api/idea-projects",
        headers=headers,
        json={
            "title": "First project",
            "conversation_ids": [conversation["id"]],
        },
    )
    assert first.status_code == 201, first.text

    second = client.post(
        "/api/idea-projects",
        headers=headers,
        json={
            "title": "Second project",
            "conversation_ids": [conversation["id"]],
        },
    )
    assert second.status_code == 400
    assert "only one" in second.json()["error"]["details"].lower()


def test_chat_rejects_an_idea_project_owned_by_another_user(client):
    owner_headers = _register(client, "idea-context-owner@test.com")
    other_headers = _register(client, "idea-context-other@test.com")
    project = client.post(
        "/api/idea-projects",
        headers=owner_headers,
        json={"title": "Private project"},
    ).json()

    response = client.post(
        "/api/chat",
        headers=other_headers,
        json={
            "message": "Continue my project",
            "idea_project_id": project["id"],
        },
    )
    assert response.status_code == 404, response.text


def test_project_chat_task_is_linked_to_project(client):
    from app.services.chat_service import _create_task_run

    headers = _register(client, "idea-task-link@test.com")
    conversation = client.post(
        "/api/conversations", headers=headers, json={"title": "Project work"}
    ).json()
    project_response = client.post(
        "/api/idea-projects",
        headers=headers,
        json={"title": "Long-running project"},
    )
    project_id = project_response.json()["id"]
    user_id = client.get("/api/auth/me", headers=headers).json()["id"]

    with SessionLocal() as db:
        task, _run = _create_task_run(
            db,
            user_id=user_id,
            conversation_id=conversation["id"],
            goal="Continue the project",
            model="test",
            idea_project_id=project_id,
        )
        task_id = task.id
        project = db.get(IdeaProject, project_id)
        assert project is not None
        assert project.task_ids == [task_id]
        assert task.trigger_data["idea_project_id"] == project_id


def test_project_chat_context_includes_only_its_owned_recent_task_history(client):
    from app.services.chat_service import _build_idea_project_context

    owner_headers = _register(client, "idea-context-history-owner@test.com")
    other_headers = _register(client, "idea-context-history-other@test.com")
    owner_id = client.get("/api/auth/me", headers=owner_headers).json()["id"]
    other_id = client.get("/api/auth/me", headers=other_headers).json()["id"]
    project_response = client.post(
        "/api/idea-projects",
        headers=owner_headers,
        json={"title": "Long-running research"},
    )
    project_id = project_response.json()["id"]

    with SessionLocal() as db:
        project = db.get(IdeaProject, project_id)
        assert project is not None
        own_task = Task(
            user_id=owner_id,
            goal="Compare current coastal heat studies",
            status="completed",
            result="Two opened scientific sources agree on humid nights.",
        )
        foreign_task = Task(
            user_id=other_id,
            goal="Private task",
            status="completed",
            result="This must never enter another user's context.",
        )
        db.add_all([own_task, foreign_task])
        db.flush()
        project.task_ids = [own_task.id, foreign_task.id]
        context = _build_idea_project_context(db, owner_id, project)

    assert "Compare current coastal heat studies" in context
    assert "Two opened scientific sources agree" in context
    assert "Private task" not in context
    assert "must never enter another user's context" not in context


def test_idea_project_requires_nonblank_title_and_authentication(client):
    headers = _register(client, "idea-validation@test.com")
    assert (
        client.post(
            "/api/idea-projects", headers=headers, json={"title": "   "}
        ).status_code
        == 400
    )
    assert client.get("/api/idea-projects").status_code == 401


def test_project_invitation_acceptance_and_shared_task_scope(client):
    owner_headers = _register(client, "idea-team-owner@test.com")
    member_headers = _register(client, "idea-team-member@test.com")
    owner_id = client.get("/api/auth/me", headers=owner_headers).json()["id"]
    member_id = client.get("/api/auth/me", headers=member_headers).json()["id"]
    conversation = client.post(
        "/api/conversations",
        headers=owner_headers,
        json={"title": "Owner private chat"},
    ).json()

    with SessionLocal() as db:
        linked_task = Task(
            user_id=owner_id, goal="Shared project task", status="completed"
        )
        unrelated_task = Task(
            user_id=owner_id, goal="Unlinked private task", status="completed"
        )
        db.add_all([linked_task, unrelated_task])
        db.commit()
        linked_task_id = linked_task.id
        unrelated_task_id = unrelated_task.id

    created = client.post(
        "/api/idea-projects",
        headers=owner_headers,
        json={
            "title": "Collaborative project",
            "task_ids": [linked_task_id],
            "conversation_ids": [conversation["id"]],
        },
    )
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]

    invite = client.post(
        f"/api/idea-projects/{project_id}/invitations",
        headers=owner_headers,
        json={"email": "idea-team-member@test.com", "role": "editor"},
    )
    assert invite.status_code == 201, invite.text
    inbox = client.get("/api/idea-projects/invitations", headers=member_headers)
    assert inbox.status_code == 200
    assert inbox.json()[0]["project_id"] == project_id
    accepted = client.post(
        f"/api/idea-projects/invitations/{invite.json()['id']}/accept",
        headers=member_headers,
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["role"] == "editor"

    shared = client.get(f"/api/idea-projects/{project_id}", headers=member_headers)
    assert shared.status_code == 200
    assert shared.json()["task_ids"] == [linked_task_id]
    assert unrelated_task_id not in shared.json()["task_ids"]
    assert shared.json()["conversation_ids"] == []
    assert (
        client.get("/api/idea-projects", headers=member_headers).json()[0]["id"]
        == project_id
    )
    project_tasks = client.get(
        f"/api/idea-projects/{project_id}/tasks", headers=member_headers
    )
    assert [task["goal"] for task in project_tasks.json()] == ["Shared project task"]
    assert (
        client.patch(
            f"/api/idea-projects/{project_id}",
            headers=member_headers,
            json={"title": "Shared project title", "expected_revision": 1},
        ).status_code
        == 200
    )

    member_conversation = client.post(
        "/api/conversations", headers=member_headers, json={"title": "Project work"}
    ).json()
    from app.services.chat_service import _create_task_run

    with SessionLocal() as db:
        member_task, _run = _create_task_run(
            db,
            user_id=member_id,
            conversation_id=member_conversation["id"],
            goal="Implement a shared project step",
            model="test",
            idea_project_id=project_id,
        )
        assert member_task.idea_project_id == project_id

    with SessionLocal() as db:
        project = db.get(IdeaProject, project_id)
        assert project is not None
        private_task = Task(
            user_id=member_id,
            goal="Member's unrelated private work",
            status="completed",
        )
        shared_member_task = Task(
            user_id=member_id,
            idea_project_id=project_id,
            goal="Shared collaborator contribution",
            status="completed",
        )
        db.add_all([private_task, shared_member_task])
        db.flush()
        project.task_ids = [*(project.task_ids or []), private_task.id]
        from app.services.chat_service import _build_idea_project_context

        context = _build_idea_project_context(db, member_id, project)

    assert "Shared collaborator contribution" in context
    assert "Member's unrelated private work" not in context
    removed = client.delete(
        f"/api/idea-projects/{project_id}/members/{member_id}",
        headers=owner_headers,
    )
    assert removed.status_code == 200
    assert (
        client.get(
            f"/api/idea-projects/{project_id}", headers=member_headers
        ).status_code
        == 404
    )


def test_project_roles_comments_history_and_version_restore(client):
    owner_headers = _register(client, "idea-version-owner@test.com")
    viewer_headers = _register(client, "idea-version-viewer@test.com")
    created = client.post(
        "/api/idea-projects",
        headers=owner_headers,
        json={
            "title": "Original title",
            "objective": "Build a robust library",
            "success_criteria": ["Pass test suite"],
        },
    )
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]
    initial_revision = created.json()["revision"]

    changed = client.patch(
        f"/api/idea-projects/{project_id}",
        headers=owner_headers,
        json={
            "title": "Updated title",
            "expected_revision": initial_revision,
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["revision"] == initial_revision + 1
    stale = client.patch(
        f"/api/idea-projects/{project_id}",
        headers=owner_headers,
        json={"title": "Stale edit", "expected_revision": initial_revision},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "PROJECT_REVISION_CONFLICT"

    viewer_invite = client.post(
        f"/api/idea-projects/{project_id}/invitations",
        headers=owner_headers,
        json={"email": "idea-version-viewer@test.com", "role": "reviewer"},
    )
    assert viewer_invite.status_code == 201
    joined = client.post(
        f"/api/idea-projects/invitations/{viewer_invite.json()['id']}/accept",
        headers=viewer_headers,
    )
    assert joined.status_code == 200
    forbidden = client.patch(
        f"/api/idea-projects/{project_id}",
        headers=viewer_headers,
        json={"title": "Unauthorized"},
    )
    assert forbidden.status_code == 403

    comment = client.post(
        f"/api/idea-projects/{project_id}/comments",
        headers=viewer_headers,
        json={"content": "The original objective is clear."},
    )
    assert comment.status_code == 201, comment.text
    history = client.get(
        f"/api/idea-projects/{project_id}/history", headers=viewer_headers
    )
    assert any(event["kind"] == "comment" for event in history.json())
    versions = client.get(
        f"/api/idea-projects/{project_id}/versions", headers=owner_headers
    )
    original = next(
        row for row in versions.json() if row["revision"] == initial_revision
    )
    restored = client.post(
        f"/api/idea-projects/{project_id}/versions/{original['id']}/restore",
        headers=owner_headers,
        json={"expected_revision": changed.json()["revision"]},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["title"] == "Original title"
    assert restored.json()["revision"] == changed.json()["revision"] + 1
