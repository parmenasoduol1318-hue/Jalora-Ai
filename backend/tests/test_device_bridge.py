from __future__ import annotations

import ctypes
import sys
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from app.api import devices as devices_api
from app.database.session import SessionLocal
from app.errors import BadRequestError, ConflictError
from app.models.device import DeviceConnection, DeviceMessage
from app.models.task import Task, TaskStep
from app.models.user import utcnow
from app.services import local_device_control
from langchain_core.messages import AIMessage
from sqlalchemy import select


def _approve_direct_action(client, headers, response):
    assert response.status_code == 202, response.text
    pending = response.json()
    assert pending["status"] == "paused_approval"
    approval = pending["approval"]
    assert approval["task_id"] == pending["task_id"]
    assert approval["run_id"] == pending["run_id"]
    approved = client.post(
        f"/api/approvals/{approval['id']}/approve", headers=headers,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "completed"
    return approved.json()


def _create_device(client, headers, scopes=None):
    return client.post(
        "/api/devices",
        headers=headers,
        json={
            "name": "Test phone",
            "platform": "android",
            "scopes": scopes or ["messages.read", "messages.draft", "messages.send"],
            "consent_confirmed": True,
        },
    )


@pytest.fixture
def local_windows_api(monkeypatch):
    monkeypatch.setattr(
        devices_api,
        "_require_local_windows",
        lambda _request: None,
    )


def test_start_menu_search_uses_installed_app_result_not_run_command_or_web():
    app_result = SimpleNamespace(
        element_info=SimpleNamespace(
            control_type="ListItem",
            automation_id="PP\ue000Notepad\ue001",
        )
    )
    run_command = SimpleNamespace(
        element_info=SimpleNamespace(
            control_type="ListItem",
            automation_id=r"C:\Windows\Notepad.exe",
        )
    )
    web_result = SimpleNamespace(
        element_info=SimpleNamespace(
            control_type="ListItem",
            automation_id="EP\ue000Notepad\ue001",
        )
    )
    search_window = SimpleNamespace(
        descendants=lambda: [run_command, web_result, app_result]
    )

    matches = local_device_control._matching_start_menu_app_results(
        search_window,
        " notepad ",
    )

    assert matches == [("Notepad", app_result)]


def test_android_companion_manifest_declares_foreground_and_accessibility_services():
    manifest = (
        Path(__file__).resolve().parents[2]
        / "android-companion"
        / "app"
        / "src"
        / "main"
        / "AndroidManifest.xml"
    ).read_text(encoding="utf-8")
    assert "CompanionForegroundService" in manifest
    assert 'android:foregroundServiceType="specialUse|location"' in manifest
    assert "ScreenAccessibilityService" in manifest
    assert 'android.permission.FOREGROUND_SERVICE' in manifest
    assert 'android.permission.POST_NOTIFICATIONS' in manifest
    assert 'android.permission.ACCESS_COARSE_LOCATION' in manifest
    assert 'android.permission.FOREGROUND_SERVICE_LOCATION' in manifest
    assert 'android:foregroundServiceType="specialUse|location"' in manifest
    assert "opt-in approximate location reporting" in manifest
    screen_service = (
        Path(__file__).resolve().parents[2]
        / "android-companion"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "jalora"
        / "companion"
        / "ScreenAccessibilityService.java"
    ).read_text(encoding="utf-8")
    assert "public final class ScreenAccessibilityService" in screen_service


def test_android_companion_gates_foreground_service_on_notification_permission():
    java_root = (
        Path(__file__).resolve().parents[2]
        / "android-companion"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "jalora"
        / "companion"
    )
    activity = (java_root / "MainActivity.java").read_text(encoding="utf-8")
    service = (
        java_root / "CompanionForegroundService.java"
    ).read_text(encoding="utf-8")
    assert "requestNotificationPermissionAndStartService()" in activity
    assert "requestPermissions(" in activity
    assert "onRequestPermissionsResult(" in activity
    assert "POST_NOTIFICATIONS" in service
    assert "PERMISSION_GRANTED" in service


def test_android_companion_reports_location_only_with_granted_location_scope():
    java_root = (
        Path(__file__).resolve().parents[2]
        / "android-companion"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "jalora"
        / "companion"
    )
    activity = (java_root / "MainActivity.java").read_text(encoding="utf-8")
    service = (
        java_root / "CompanionForegroundService.java"
    ).read_text(encoding="utf-8")
    assert 'hasScope(requestedScopes, "location.report")' in activity
    assert "REQUEST_LOCATION_PERMISSION" in activity
    assert '"/api/devices/location/report"' in service
    assert "locationReportingEnabled()" in service
    assert "hasApproximateLocationPermission()" in service


def test_device_pairing_requires_consent_and_valid_scope(client, auth_headers):
    headers = auth_headers("device-consent@test.com")
    no_consent = client.post(
        "/api/devices",
        headers=headers,
        json={
            "name": "Phone",
            "platform": "android",
            "scopes": ["messages.read"],
            "consent_confirmed": False,
        },
    )
    assert no_consent.status_code == 400
    invalid_scope = client.post(
        "/api/devices",
        headers=headers,
        json={
            "name": "Phone",
            "platform": "android",
            "scopes": ["calls.answer"],
            "consent_confirmed": True,
        },
    )
    assert invalid_scope.status_code == 400


def test_location_reporting_requires_android_target_approval(client, auth_headers):
    headers = auth_headers("device-location-platform@test.com")
    non_android = client.post(
        "/api/devices/pair-requests",
        headers=headers,
        json={
            "name": "Desktop",
            "platform": "windows",
            "scopes": ["location.report"],
            "consent_confirmed": True,
        },
    )
    assert non_android.status_code == 400
    assert non_android.json()["error"]["code"] == "DEVICE_LOCATION_PLATFORM_UNSUPPORTED"

    direct_pair = client.post(
        "/api/devices",
        headers=headers,
        json={
            "name": "Phone",
            "platform": "android",
            "scopes": ["location.report"],
            "consent_confirmed": True,
        },
    )
    assert direct_pair.status_code == 400
    assert direct_pair.json()["error"]["code"] == "TARGET_DEVICE_APPROVAL_REQUIRED"


def test_device_scope_catalog_matches_supported_permissions(
    client, auth_headers
):
    headers = auth_headers("device-scope-catalog@test.com")
    response = client.get("/api/devices/scopes", headers=headers)

    assert response.status_code == 200
    result = response.json()
    assert {scope["id"] for scope in result["scopes"]} == {
        "messages.read",
        "messages.draft",
        "messages.send",
        "remote.browser.open_url",
        "remote.screen.control",
        "location.report",
        "windows.apps.launch",
        "windows.screen.read",
        "windows.screen.control",
        "android.apps.launch",
        "android.screen.read",
        "android.screen.control",
    }
    assert "native accessibility companion" in result["note"]
    assert "approximate-location permission" in result["note"]


def test_last_known_device_location_is_owner_scoped(client, auth_headers):
    headers = auth_headers("device-location@test.com")
    unauthorized = _create_device(client, headers, scopes=["messages.read"])
    assert unauthorized.status_code == 200, unauthorized.text
    unauthorized_report = client.post(
        "/api/devices/location/report",
        headers={"Authorization": f"Bearer {unauthorized.json()['device_token']}"},
        json={"latitude": -1.2921, "longitude": 36.8219},
    )
    assert unauthorized_report.status_code == 403
    unauthorized_read = client.get(
        f"/api/devices/{unauthorized.json()['id']}/location",
        headers=headers,
    )
    assert unauthorized_read.status_code == 403

    request = client.post(
        "/api/devices/pair-requests",
        headers=headers,
        json={
            "name": "Location-enabled phone",
            "platform": "android",
            "scopes": ["messages.read", "location.report"],
            "consent_confirmed": True,
        },
    )
    assert request.status_code == 200, request.text
    pair = request.json()
    pairing_code = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_code"][0]
    created = client.post(
        f"/api/devices/pair-requests/{pair['id']}/approve",
        json={"confirm": True, "pairing_code": pairing_code},
    )
    assert created.status_code == 200, created.text
    result = created.json()
    token = result["device_token"]
    device_id = result["device"]["id"]
    device_headers = {"Authorization": f"Bearer {token}"}
    captured_at = utcnow()

    report = client.post(
        "/api/devices/location/report",
        headers=device_headers,
        json={
            "latitude": -1.2921,
            "longitude": 36.8219,
            "accuracy_m": 25,
            "captured_at": captured_at.isoformat(),
        },
    )
    assert report.status_code == 200, report.text
    assert report.json()["reported"] is True

    read = client.get(
        f"/api/devices/{device_id}/location",
        headers=headers,
    )
    assert read.status_code == 200, read.text
    assert read.json()["status"] == "last_known"
    assert read.json()["location"]["latitude"] == -1.2921
    assert read.json()["location"]["longitude"] == 36.8219
    assert read.json()["location"]["reported_at"]
    assert read.json()["location"]["captured_at"]

    stale_report = client.post(
        "/api/devices/location/report",
        headers=device_headers,
        json={
            "latitude": -1.2921,
            "longitude": 36.8219,
            "captured_at": (utcnow() - timedelta(days=2)).isoformat(),
        },
    )
    assert stale_report.status_code == 400
    assert stale_report.json()["error"]["code"] == "INVALID_LOCATION_TIMESTAMP"

    out_of_order_report = client.post(
        "/api/devices/location/report",
        headers=device_headers,
        json={
            "latitude": -1.2921,
            "longitude": 36.8219,
            "captured_at": (captured_at - timedelta(seconds=1)).isoformat(),
        },
    )
    assert out_of_order_report.status_code == 409
    assert out_of_order_report.json()["error"]["code"] == "STALE_DEVICE_LOCATION"

    outsider = auth_headers("device-location-outsider@test.com")
    denied = client.get(
        f"/api/devices/{device_id}/location",
        headers=outsider,
    )
    assert denied.status_code == 404

    revoked = client.delete(f"/api/devices/{device_id}", headers=headers)
    assert revoked.status_code == 200
    revoked_row = next(
        row for row in client.get("/api/devices", headers=headers).json()
        if row["id"] == device_id
    )
    assert revoked_row["last_location"] is None
    report_after_revoke = client.post(
        "/api/devices/location/report",
        headers=device_headers,
        json={"latitude": -1.2921, "longitude": 36.8219},
    )
    assert report_after_revoke.status_code == 401


def test_device_message_reply_is_edited_approved_and_delivered(client, auth_headers):
    user_headers = auth_headers("device-flow@test.com")
    created = _create_device(client, user_headers)
    assert created.status_code == 200, created.text
    result = created.json()
    token = result["device_token"]
    device_id = result["id"]
    with SessionLocal() as db:
        row = db.get(DeviceConnection, device_id)
        assert row is not None
        assert row.token_hash != token

    device_headers = {"Authorization": f"Bearer {token}"}
    received = client.post(
        "/api/devices/inbox",
        headers=device_headers,
        json={
            "external_id": "notification-123",
            "source_app": "Messages",
            "sender": "A contact",
            "content": "Can you call me later?",
        },
    )
    assert received.status_code == 200, received.text
    message = received.json()
    duplicate = client.post(
        "/api/devices/inbox",
        headers=device_headers,
        json={
            "external_id": "notification-123",
            "source_app": "Messages",
            "sender": "A contact",
            "content": "Can you call me later?",
        },
    )
    assert duplicate.json()["id"] == message["id"]

    draft = client.patch(
        f"/api/devices/inbox/{message['id']}",
        headers=user_headers,
        json={"draft_reply": "Yes, I can call at 3."},
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["status"] == "completed"
    assert draft.json()["task_id"]
    with SessionLocal() as db:
        task = db.get(Task, draft.json()["task_id"])
        assert task is not None
        step = db.scalar(
            select(TaskStep).where(
                TaskStep.task_id == task.id,
                TaskStep.tool_id == "save_device_reply_draft",
            )
        )
        assert step is not None
        assert step.result_data["execution_result"]["output"]["draft_reply"] == (
            "Yes, I can call at 3."
        )
    not_confirmed = client.post(
        f"/api/devices/inbox/{message['id']}/approve",
        headers=user_headers,
        json={"reply": "Edited: I'll call at 3.", "confirm_send": False},
    )
    assert not_confirmed.status_code == 400

    approved = client.post(
        f"/api/devices/inbox/{message['id']}/approve",
        headers=user_headers,
        json={"reply": "Edited: I'll call at 3.", "confirm_send": True},
    )
    _approve_direct_action(client, user_headers, approved)
    queued = client.get("/api/devices/inbox", headers=user_headers)
    assert queued.status_code == 200
    saved_message = next(row for row in queued.json() if row["id"] == message["id"])
    assert saved_message["draft_reply"] == "Edited: I'll call at 3."
    assert saved_message["action_status"] == "queued"

    actions = client.get("/api/devices/actions", headers=device_headers)
    assert actions.status_code == 200, actions.text
    assert actions.json() == [
        {
            "id": message["id"],
            "external_id": "notification-123",
            "source_app": "Messages",
            "reply": "Edited: I'll call at 3.",
        }
    ]
    acknowledged = client.post(
        f"/api/devices/actions/{message['id']}/ack", headers=device_headers
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "delivered"


def test_device_message_delete_uses_shared_strict_approval(
    client, auth_headers, fake_router
):
    headers = auth_headers("device-message-delete@test.com")
    paired = _create_device(client, headers)
    assert paired.status_code == 200, paired.text
    received = client.post(
        "/api/devices/inbox",
        headers={"Authorization": f"Bearer {paired.json()['device_token']}"},
        json={
            "external_id": "delete-me",
            "source_app": "Messages",
            "sender": "A contact",
            "content": "An unsent notification.",
        },
    )
    assert received.status_code == 200, received.text
    message_id = received.json()["id"]

    pending = client.delete(
        f"/api/devices/inbox/{message_id}", headers=headers,
    )
    assert pending.status_code == 202, pending.text
    with SessionLocal() as db:
        assert db.get(DeviceMessage, message_id) is not None
        task = db.get(Task, pending.json()["task_id"])
        assert task is not None
        step = db.scalar(
            select(TaskStep).where(
                TaskStep.task_id == task.id,
                TaskStep.tool_id == "delete_device_message",
            )
        )
        assert step is not None
        assert step.status != "done"

    completed = _approve_direct_action(client, headers, pending)
    assert completed["status"] == "completed"
    with SessionLocal() as db:
        assert db.get(DeviceMessage, message_id) is None
        task = db.get(Task, pending.json()["task_id"])
        assert task is not None
        step = db.scalar(
            select(TaskStep).where(
                TaskStep.task_id == task.id,
                TaskStep.tool_id == "delete_device_message",
            )
        )
        assert step is not None
        assert step.result_data["execution_result"]["output"]["deleted"] is True


def test_device_scopes_and_revocation_are_enforced(client, auth_headers):
    user_headers = auth_headers("device-scopes@test.com")
    response = _create_device(
        client, user_headers, scopes=["messages.read"]
    )
    token = response.json()["device_token"]
    device_headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/devices/actions", headers=device_headers).status_code == 403

    received = client.post(
        "/api/devices/inbox",
        headers=device_headers,
        json={
            "external_id": "read-only-1",
            "source_app": "Chat",
            "content": "A message",
        },
    )
    assert received.status_code == 200
    no_draft = client.patch(
        f"/api/devices/inbox/{received.json()['id']}",
        headers=user_headers,
        json={"draft_reply": "A reply"},
    )
    assert no_draft.status_code == 403
    queued = client.post(
        f"/api/devices/inbox/{received.json()['id']}/approve",
        headers=user_headers,
        json={"reply": "A reply", "confirm_send": True},
    )
    assert queued.status_code == 403

    device_id = response.json()["id"]
    assert client.delete(f"/api/devices/{device_id}", headers=user_headers).status_code == 200
    assert client.get("/api/devices/actions", headers=device_headers).status_code == 401


def test_device_connectivity_uses_recent_authenticated_heartbeat(
    client, auth_headers
):
    user_headers = auth_headers("device-heartbeat@test.com")
    response = _create_device(
        client,
        user_headers,
        scopes=["messages.read"],
    )
    assert response.status_code == 200, response.text
    device = response.json()
    device_headers = {"Authorization": f"Bearer {device['device_token']}"}

    listed = client.get("/api/devices", headers=user_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["registration_status"] == "paired"
    assert listed.json()[0]["connectivity"] == "unknown"

    heartbeat = client.post("/api/devices/heartbeat", headers=device_headers)
    assert heartbeat.status_code == 200, heartbeat.text
    assert heartbeat.json()["reachability"] == "online"
    listed = client.get("/api/devices", headers=user_headers)
    assert listed.json()[0]["connectivity"] == "online"

    with SessionLocal() as db:
        row = db.get(DeviceConnection, device["id"])
        assert row is not None
        row.last_seen_at = utcnow() - timedelta(seconds=91)
        db.commit()

    listed = client.get("/api/devices", headers=user_headers)
    assert listed.json()[0]["connectivity"] == "offline"


def test_message_assist_generates_draft_without_agent_tools(
    client, auth_headers, fake_router
):
    headers = auth_headers("device-assist@test.com")
    fake_router.script.append(AIMessage(content="I will reply tomorrow."))
    paired = _create_device(client, headers, scopes=["messages.read", "messages.draft"])
    token = paired.json()["device_token"]
    received = client.post(
        "/api/devices/inbox",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "external_id": "assist-1",
            "source_app": "Chat",
            "sender": "A contact",
            "content": "Please reply tomorrow.",
        },
    )
    message_id = received.json()["id"]

    response = client.post(
        f"/api/devices/inbox/{message_id}/assist",
        headers=headers,
        json={"mode": "draft"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["reply"] == "I will reply tomorrow."
    assert response.json()["task_id"]
    assert response.json()["run_id"]
    with SessionLocal() as db:
        message = db.get(DeviceMessage, message_id)
        assert message is not None
        assert message.draft_reply == "I will reply tomorrow."
        task = db.get(Task, response.json()["task_id"])
        assert task is not None
        assert task.run_id == response.json()["run_id"]
        step = db.scalar(
            select(TaskStep).where(
                TaskStep.task_id == task.id,
                TaskStep.tool_id == "assist_device_message",
            )
        )
        assert step is not None
        assert step.result_data["execution_result"]["output"]["reply"] == (
            "I will reply tomorrow."
        )


def test_local_app_registration_requires_explicit_consent(
    client, auth_headers, local_windows_api
):
    headers = auth_headers("local-app-consent@test.com")
    response = client.post(
        "/api/devices/local/apps",
        headers=headers,
        json={
            "name": "Trusted App",
            "executable_path": r"C:\Apps\trusted.exe",
            "consent_confirmed": False,
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "LOCAL_APP_CONSENT_REQUIRED"


def test_local_app_launch_requires_explicit_confirmation(
    client, auth_headers, monkeypatch, tmp_path, local_windows_api
):
    headers = auth_headers("local-app-confirm@test.com")
    executable = tmp_path / "trusted-app.exe"
    executable.write_bytes(b"test executable placeholder")
    monkeypatch.setattr(
        devices_api.local_device_control,
        "validate_executable_path",
        lambda value: str(executable) if value == str(executable) else "",
    )
    registration = client.post(
        "/api/devices/local/apps",
        headers=headers,
        json={
            "name": "Trusted App",
            "executable_path": str(executable),
            "consent_confirmed": True,
        },
    )
    assert registration.status_code == 200, registration.text
    app_id = registration.json()["id"]
    response = client.post(
        f"/api/devices/local/apps/{app_id}/launch",
        headers=headers,
        json={"confirm": False},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "APP_ACTION_CONFIRMATION_REQUIRED"


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="Approving this test runs native Windows local-app control.",
)
def test_local_app_actions_require_registration_consent_and_confirmation(
    client, auth_headers, monkeypatch, tmp_path, local_windows_api
):
    headers = auth_headers("local-app@test.com")
    executable = tmp_path / "trusted-app.exe"
    executable.write_bytes(b"test executable placeholder")
    monkeypatch.setattr(
        devices_api.local_device_control,
        "validate_executable_path",
        lambda value: str(executable) if value == str(executable) else "",
    )
    registration = client.post(
        "/api/devices/local/apps",
        headers=headers,
        json={
            "name": "Trusted App",
            "executable_path": str(executable),
            "consent_confirmed": True,
        },
    )
    assert registration.status_code == 200, registration.text
    app_id = registration.json()["id"]

    launch_calls = []
    monkeypatch.setattr(
        devices_api.local_device_control,
        "launch_local_app",
        lambda user_id, selected_app_id, path: (
            launch_calls.append((user_id, selected_app_id, path))
            or {"status": "started", "process_id": 321}
        ),
    )
    not_confirmed = client.post(
        f"/api/devices/local/apps/{app_id}/launch",
        headers=headers,
        json={"confirm": False},
    )
    assert not_confirmed.status_code == 400
    launched = client.post(
        f"/api/devices/local/apps/{app_id}/launch",
        headers=headers,
        json={"confirm": True},
    )
    _approve_direct_action(client, headers, launched)
    assert len(launch_calls) == 1

    close_calls = []
    monkeypatch.setattr(
        devices_api.local_device_control,
        "close_local_app",
        lambda user_id, selected_app_id: (
            close_calls.append((user_id, selected_app_id))
            or {"status": "close_requested", "process_id": 321, "windows_notified": 1}
        ),
    )
    closed = client.post(
        f"/api/devices/local/apps/{app_id}/close",
        headers=headers,
        json={"confirm": True},
    )
    _approve_direct_action(client, headers, closed)
    assert len(close_calls) == 1

    input_calls = []
    monkeypatch.setattr(
        devices_api.local_device_control,
        "interact_with_local_app",
        lambda user_id, selected_app_id, **kwargs: (
            input_calls.append((user_id, selected_app_id, kwargs))
            or (
                {"status": "typed", "characters": len(kwargs["text"])}
                if kwargs["action"] == "type"
                else {"status": "clicked"}
            )
        ),
    )
    unconfirmed_input = client.post(
        f"/api/devices/local/apps/{app_id}/interact",
        headers=headers,
        json={"action": "type", "text": "Draft only", "confirm": False},
    )
    assert unconfirmed_input.status_code == 400
    malformed_click = client.post(
        f"/api/devices/local/apps/{app_id}/interact",
        headers=headers,
        json={"action": "click", "x": 20, "confirm": True},
    )
    assert malformed_click.status_code == 400
    typed = client.post(
        f"/api/devices/local/apps/{app_id}/interact",
        headers=headers,
        json={"action": "type", "text": "Draft only", "confirm": True},
    )
    _approve_direct_action(client, headers, typed)
    assert input_calls[0][2] == {"action": "type", "text": "Draft only"}
    clicked = client.post(
        f"/api/devices/local/apps/{app_id}/interact",
        headers=headers,
        json={"action": "click", "x": 20, "y": 30, "confirm": True},
    )
    _approve_direct_action(client, headers, clicked)
    assert input_calls[1][2] == {"action": "click", "x": 20, "y": 30}
    scrolled = client.post(
        f"/api/devices/local/apps/{app_id}/interact",
        headers=headers,
        json={
            "action": "scroll",
            "x": 20,
            "y": 30,
            "direction": "down",
            "amount": 4,
            "confirm": True,
        },
    )
    _approve_direct_action(client, headers, scrolled)
    assert input_calls[2][2] == {
        "action": "scroll",
        "x": 20,
        "y": 30,
        "direction": "down",
        "amount": 4,
    }


def test_local_app_controls_are_user_scoped(
    client, auth_headers, monkeypatch, tmp_path, local_windows_api
):
    owner_headers = auth_headers("local-app-owner@test.com")
    other_headers = auth_headers("local-app-other@test.com")
    executable = tmp_path / "approved.exe"
    executable.write_bytes(b"test executable placeholder")
    monkeypatch.setattr(
        devices_api.local_device_control,
        "validate_executable_path",
        lambda value: str(executable) if value == str(executable) else "",
    )
    created = client.post(
        "/api/devices/local/apps",
        headers=owner_headers,
        json={
            "name": "Owner app",
            "executable_path": str(executable),
            "consent_confirmed": True,
        },
    )
    app_id = created.json()["id"]

    denied = client.post(
        f"/api/devices/local/apps/{app_id}/launch",
        headers=other_headers,
        json={"confirm": True},
    )
    assert denied.status_code == 404


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="Approving this test runs native Windows local-app control.",
)
def test_local_inspection_and_accessible_click_require_confirmation(
    client, auth_headers, monkeypatch, tmp_path, local_windows_api
):
    headers = auth_headers("local-inspection@test.com")
    executable = tmp_path / "inspectable.exe"
    executable.write_bytes(b"test executable placeholder")
    monkeypatch.setattr(
        devices_api.local_device_control,
        "validate_executable_path",
        lambda value: str(executable) if value == str(executable) else "",
    )
    created = client.post(
        "/api/devices/local/apps",
        headers=headers,
        json={
            "name": "Inspectable App",
            "executable_path": str(executable),
            "consent_confirmed": True,
        },
    )
    assert created.status_code == 200, created.text
    app_id = created.json()["id"]

    inspections = []
    monkeypatch.setattr(
        devices_api.local_device_control,
        "inspect_local_app",
        lambda user_id, selected_app_id, *, mode: (
            inspections.append((user_id, selected_app_id, mode))
            or {"mode": mode, "controls": [], "truncated": False}
        ),
    )
    denied_inspection = client.post(
        f"/api/devices/local/apps/{app_id}/inspect",
        headers=headers,
        json={"mode": "accessibility", "confirm": False},
    )
    assert denied_inspection.status_code == 400
    assert inspections == []
    inspected = client.post(
        f"/api/devices/local/apps/{app_id}/inspect",
        headers=headers,
        json={"mode": "accessibility", "confirm": True},
    )
    _approve_direct_action(client, headers, inspected)
    assert inspections[0][2] == "accessibility"

    clicks = []
    monkeypatch.setattr(
        devices_api.local_device_control,
        "click_accessible_control",
        lambda user_id, selected_app_id, *, name, automation_id: (
            clicks.append((user_id, selected_app_id, name, automation_id))
            or {
                "status": "clicked",
                "verified": True,
                "verification": "accessibility_tree_changed",
            }
        ),
    )
    denied_click = client.post(
        f"/api/devices/local/apps/{app_id}/click-control",
        headers=headers,
        json={"name": "Send", "confirm": False},
    )
    assert denied_click.status_code == 400
    assert clicks == []
    clicked = client.post(
        f"/api/devices/local/apps/{app_id}/click-control",
        headers=headers,
        json={"name": "Send", "automation_id": "send-button", "confirm": True},
    )
    _approve_direct_action(client, headers, clicked)
    assert clicks[0][2:] == ("Send", "send-button")


def test_local_app_process_tracker_only_closes_owned_process(monkeypatch):
    class FakeProcess:
        pid = 1234

        def poll(self):
            return None

        def wait(self, timeout=None):
            raise local_device_control.subprocess.TimeoutExpired("trusted.exe", timeout)

    monkeypatch.setattr(
        local_device_control,
        "validate_executable_path",
        lambda value: value,
    )
    def fake_popen(args, **kwargs):
        assert args == ["C:\\trusted.exe"]
        assert kwargs["shell"] is False
        return FakeProcess()

    monkeypatch.setattr(local_device_control.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(
        local_device_control,
        "_request_window_close",
        lambda process_id: 1 if process_id == 1234 else 0,
    )
    launched = local_device_control.launch_local_app("owner", "app", "C:\\trusted.exe")
    assert launched["status"] == "started"
    closed = local_device_control.close_local_app("owner", "app")
    assert closed["status"] == "close_requested"

    with pytest.raises(ConflictError, match="only an app process it launched"):
        local_device_control.close_local_app("other-user", "app")
    with local_device_control._process_lock:
        local_device_control._launched_processes.pop(("owner", "app"), None)
        local_device_control._launched_windows.pop(("owner", "app"), None)
        local_device_control._launch_window_baselines.pop(("owner", "app"), None)
        local_device_control._shell_launch_targets.pop(("owner", "app"), None)


def test_local_app_close_is_verified_only_after_process_exit(monkeypatch):
    class FakeProcess:
        pid = 4321

        def poll(self):
            return None

        def wait(self, timeout=None):
            assert timeout == 2
            return 0

    monkeypatch.setattr(
        local_device_control,
        "validate_executable_path",
        lambda value: value,
    )
    monkeypatch.setattr(
        local_device_control.subprocess,
        "Popen",
        lambda *_args, **_kwargs: FakeProcess(),
    )
    monkeypatch.setattr(local_device_control, "_request_window_close", lambda _pid: 1)

    local_device_control.launch_local_app("owner", "app", "C:\\trusted.exe")
    closed = local_device_control.close_local_app("owner", "app")

    assert closed["status"] == "closed"
    assert closed["process_id"] == 4321
    with local_device_control._process_lock:
        assert ("owner", "app") not in local_device_control._launched_processes


def test_packaged_app_frame_is_owned_only_when_launched_process_is_descendant(
    monkeypatch,
):
    class FakeFunction:
        def __init__(self, function):
            self.function = function
            self._argtypes = None

        @property
        def argtypes(self):
            return self._argtypes

        @argtypes.setter
        def argtypes(self, value):
            if not all(
                callable(getattr(arg_type, "from_param", None))
                for arg_type in value
            ):
                raise TypeError("Win32 argument types must be ctypes parameter types.")
            self._argtypes = value

        def __call__(self, *args):
            return self.function(*args)

    class FakeUser32:
        def __init__(self):
            self.process_ids = {100: 10, 101: 20, 102: 30}
            self.children = {100: [101]}
            self.GetForegroundWindow = FakeFunction(lambda: 100)
            self.GetWindowThreadProcessId = FakeFunction(self.get_process_id)
            self.EnumChildWindows = FakeFunction(self.enum_child_windows)
            self.GetClientRect = FakeFunction(self.get_client_rect)

        def get_process_id(self, hwnd, process_id):
            process_id._obj.value = self.process_ids[int(hwnd)]
            return 1

        def enum_child_windows(self, hwnd, callback, parameter):
            for child_hwnd in self.children.get(int(hwnd), []):
                callback(child_hwnd, parameter)
            return 1

        @staticmethod
        def get_client_rect(_hwnd, rect):
            rect._obj.left = 0
            rect._obj.top = 0
            rect._obj.right = 640
            rect._obj.bottom = 480
            return 1

    class FakeWindow:
        @staticmethod
        def exists(timeout):
            return timeout == 1

    class FakeDesktop:
        @staticmethod
        def window(handle):
            assert handle == 100
            return FakeWindow()

    class FakePywinauto:
        @staticmethod
        def Desktop(backend):
            assert backend == "uia"
            return FakeDesktop()

    user32 = FakeUser32()
    monkeypatch.setattr(local_device_control.os, "name", "nt")
    monkeypatch.setattr(
        local_device_control.ctypes,
        "WinDLL",
        lambda *_args, **_kwargs: user32,
        raising=False,
    )
    monkeypatch.setitem(sys.modules, "pywinauto", FakePywinauto)

    _, hwnd, _ = local_device_control._foreground_app_window(20)
    assert hwnd == 100
    assert local_device_control._uia_window(20, hwnd) is not None

    with pytest.raises(ConflictError, match="selected Jalora-launched app"):
        local_device_control._foreground_app_window(30)


def test_exited_launcher_remains_running_when_its_new_app_window_is_open(monkeypatch):
    class ExitedProcess:
        pid = 731

        @staticmethod
        def poll():
            return 0

    key = ("packaged-app-user", "calculator")
    target = local_device_control._WindowTarget(hwnd=880, process_id=731)
    monkeypatch.setattr(
        local_device_control, "_launched_processes", {key: ExitedProcess()}
    )
    monkeypatch.setattr(local_device_control, "_launched_windows", {})
    monkeypatch.setattr(local_device_control, "_launch_window_baselines", {key: {44}})
    monkeypatch.setattr(
        local_device_control,
        "_find_launched_window",
        lambda process_id, baseline: (
            target if process_id == 731 and baseline == {44} else None
        ),
    )
    monkeypatch.setattr(
        local_device_control,
        "_window_target_is_open",
        lambda selected: selected == target,
    )

    assert local_device_control.is_running(*key)
    assert local_device_control._app_window_target(*key) == (731, 880)


def test_accessibility_inspection_uses_tracked_window_without_foreground(
    monkeypatch,
):
    monkeypatch.setattr(local_device_control.os, "name", "nt")
    monkeypatch.setattr(
        local_device_control,
        "_app_window_target",
        lambda _user_id, _app_id: (812, 900),
    )
    monkeypatch.setattr(
        local_device_control,
        "_uia_window",
        lambda process_id, hwnd: (
            SimpleNamespace(descendants=list)
            if (process_id, hwnd) == (812, 900)
            else pytest.fail("UIA must use the tracked app window.")
        ),
    )
    monkeypatch.setattr(
        local_device_control,
        "_foreground_app_window",
        lambda *_args, **_kwargs: pytest.fail(
            "Accessibility inspection must not require foreground focus."
        ),
    )

    assert local_device_control.inspect_local_app("user", "app") == {
        "mode": "accessibility",
        "controls": [],
        "truncated": False,
    }


def test_click_accessible_control_deduplicates_ui_automation_runtime_ids(
    monkeypatch,
):
    monkeypatch.setattr(local_device_control.os, "name", "nt")
    clicked = []

    def control():
        return SimpleNamespace(
            element_info=SimpleNamespace(
                name="Empty Recycle Bin",
                automation_id="",
                runtime_id=[42, 7995420, 4, 79],
                control_type="Button",
            ),
            is_enabled=lambda: True,
            is_visible=lambda: True,
            click_input=lambda: clicked.append(True),
        )

    window = SimpleNamespace(descendants=lambda: [control(), control()])
    monkeypatch.setattr(
        local_device_control, "_app_window_target", lambda *_args: (812, 900)
    )
    monkeypatch.setattr(local_device_control, "_focus_app_window", lambda *_args: None)
    monkeypatch.setattr(
        local_device_control,
        "_foreground_app_window",
        lambda *_args: (None, 900, None),
    )
    monkeypatch.setattr(local_device_control, "_uia_window", lambda *_args: window)
    monkeypatch.setattr(
        local_device_control, "_ensure_foreground_window", lambda *_args: None
    )

    result = local_device_control.click_accessible_control(
        "user", "app", name="Empty Recycle Bin"
    )

    assert result["status"] == "clicked"
    assert clicked == [True]


def test_focus_app_window_activates_only_the_verified_window(monkeypatch):
    foreground = {"hwnd": 100}
    attached = []

    def get_window_thread_id(hwnd, _process_id):
        return {100: 31, 200: 41}[int(hwnd)]

    def set_foreground(hwnd):
        foreground["hwnd"] = int(hwnd)
        return 1

    user32 = SimpleNamespace(
        IsWindow=lambda _hwnd: 1,
        GetForegroundWindow=lambda: foreground["hwnd"],
        GetWindowThreadProcessId=get_window_thread_id,
        AttachThreadInput=lambda source, target, attach: (
            attached.append((source, target, bool(attach))) or 1
        ),
        ShowWindow=lambda _hwnd, _command: 1,
        BringWindowToTop=lambda _hwnd: 1,
        SetForegroundWindow=set_foreground,
        SetActiveWindow=lambda hwnd: hwnd,
    )
    kernel32 = SimpleNamespace(GetCurrentThreadId=lambda: 10)
    monkeypatch.setattr(
        local_device_control.ctypes,
        "WinDLL",
        lambda name, **_kwargs: user32 if name == "user32" else kernel32,
        raising=False,
    )
    monkeypatch.setattr(
        local_device_control,
        "_window_process_ids",
        lambda _user32, hwnd: {812} if hwnd == 200 else {999},
    )

    local_device_control._focus_app_window(812, 200)

    assert foreground["hwnd"] == 200
    assert attached


def test_recycle_bin_launch_uses_verified_explorer_window(monkeypatch, tmp_path):
    explorer = tmp_path / "explorer.exe"
    explorer.write_bytes(b"test executable placeholder")
    monkeypatch.setenv("WINDIR", str(tmp_path))
    monkeypatch.setattr(
        local_device_control,
        "validate_executable_path",
        lambda _value: str(explorer.resolve()),
    )

    class FakeProcess:
        pid = 811

        def poll(self):
            return 0

    commands = []
    monkeypatch.setattr(
        local_device_control.subprocess,
        "Popen",
        lambda args, **kwargs: commands.append((args, kwargs)) or FakeProcess(),
    )
    target = local_device_control._WindowTarget(
        hwnd=900,
        process_id=812,
        title="Recycle Bin",
        executable_path=str(explorer.resolve()),
    )
    discoveries = []

    def find_recycle_bin(path):
        assert path == str(explorer.resolve())
        discoveries.append(path)
        return [] if len(discoveries) == 1 else [target]

    monkeypatch.setattr(
        local_device_control, "_recycle_bin_windows", find_recycle_bin
    )
    monkeypatch.setattr(
        local_device_control,
        "_window_target_is_open",
        lambda selected: selected == target,
    )
    key = ("recycle-test-user", "recycle-bin-app")

    try:
        result = local_device_control.launch_local_app(
            *key,
            str(explorer),
            launch_target="recycle_bin",
        )

        assert result["status"] == "started"
        assert commands[0][0] == [
            str(explorer.resolve()),
            "shell:RecycleBinFolder",
        ]
        assert commands[0][1]["shell"] is False
        assert local_device_control.is_running(*key)
    finally:
        with local_device_control._process_lock:
            local_device_control._launched_processes.pop(key, None)
            local_device_control._launched_windows.pop(key, None)
            local_device_control._launch_window_baselines.pop(key, None)
            local_device_control._shell_launch_targets.pop(key, None)


def test_launch_local_app_reuses_and_focuses_tracked_window(monkeypatch, tmp_path):
    executable = tmp_path / "example.exe"
    executable.write_bytes(b"test executable placeholder")
    target = local_device_control._WindowTarget(
        hwnd=900,
        process_id=812,
        title="Example",
        executable_path=str(executable.resolve()),
    )
    key = ("recycle-test-user", "recycle-bin-app")
    focused = []
    monkeypatch.setattr(
        local_device_control,
        "validate_executable_path",
        lambda _value: str(executable.resolve()),
    )
    monkeypatch.setitem(local_device_control._launched_windows, key, target)
    monkeypatch.setattr(
        local_device_control,
        "_window_target_is_open",
        lambda selected: selected == target,
    )
    monkeypatch.setattr(
        local_device_control,
        "_focus_app_window",
        lambda process_id, hwnd: focused.append((process_id, hwnd)),
    )
    monkeypatch.setattr(
        local_device_control.subprocess,
        "Popen",
        lambda *_args, **_kwargs: pytest.fail("An already-open app must not relaunch."),
    )

    result = local_device_control.launch_local_app(*key, str(executable))

    assert result == {
        "status": "already_running",
        "process_id": 812,
        "window_process_id": 812,
        "window_handle": 900,
    }
    assert focused == [(812, 900)]


def test_recycle_bin_windows_accepts_file_explorer_title(monkeypatch, tmp_path):
    explorer = str((tmp_path / "explorer.exe").resolve())
    other_executable = str((tmp_path / "other.exe").resolve())

    def fake_process(process_id):
        executable = explorer if process_id == 812 else other_executable
        return SimpleNamespace(exe=lambda: executable)

    monkeypatch.setitem(
        sys.modules,
        "psutil",
        SimpleNamespace(Error=OSError, Process=fake_process),
    )
    monkeypatch.setattr(
        local_device_control,
        "_top_level_windows",
        lambda: [
            (900, 812, "Recycle Bin - File Explorer"),
            (901, 812, "Documents - File Explorer"),
            (902, 813, "Recycle Bin"),
        ],
    )

    assert local_device_control._recycle_bin_windows(explorer) == [
        local_device_control._WindowTarget(
            hwnd=900,
            process_id=812,
            title="Recycle Bin - File Explorer",
            executable_path=explorer,
        )
    ]


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="This test exercises native Windows desktop input.",
)
def test_local_input_is_limited_to_foreground_owned_app(monkeypatch):
    class FakeProcess:
        pid = 1234

        def poll(self):
            return None

    class FakeFunction:
        def __init__(self, func):
            self.func = func
            self.argtypes = None
            self.restype = None

        def __call__(self, *args):
            return self.func(*args)

    class FakeUser32:
        def __init__(self):
            self.cursor = None
            self.ClientToScreen = FakeFunction(self.client_to_screen)
            self.SetCursorPos = FakeFunction(self.set_cursor_pos)

        def client_to_screen(self, _hwnd, point):
            point_value = ctypes.cast(
                point, ctypes.POINTER(ctypes.wintypes.POINT)
            ).contents
            point_value.x += 50
            point_value.y += 60
            return 1

        def set_cursor_pos(self, x, y):
            self.cursor = (x, y)
            return 1

    fake_user32 = FakeUser32()
    sent_batches = []
    monkeypatch.setattr(
        local_device_control,
        "_launched_processes",
        {("owner", "app"): FakeProcess()},
    )
    monkeypatch.setattr(
        local_device_control,
        "_foreground_app_window",
        lambda _pid, _expected_hwnd=None: (
            fake_user32,
            55,
            type(
                "Rect",
                (),
                {"left": 0, "top": 0, "right": 400, "bottom": 300},
            )(),
        ),
    )
    monkeypatch.setattr(
        local_device_control,
        "_ensure_foreground_window",
        lambda process_id, hwnd: (
            None if (process_id, hwnd) == (1234, 55) else pytest.fail("Wrong app window")
        ),
    )
    monkeypatch.setattr(
        local_device_control,
        "_send_inputs",
        lambda _user32, inputs: sent_batches.append(inputs),
    )

    click = local_device_control.interact_with_local_app(
        "owner", "app", action="click", x=100, y=120
    )
    assert click == {"status": "clicked", "x": 100, "y": 120}
    assert fake_user32.cursor == (150, 180)

    typed = local_device_control.interact_with_local_app(
        "owner", "app", action="type", text="Hello"
    )
    assert typed == {"status": "typed", "characters": 5}
    assert len(sent_batches[-1]) == 10

    key = local_device_control.interact_with_local_app(
        "owner", "app", action="key", key="Enter"
    )
    assert key == {"status": "key_pressed", "key": "ENTER"}
    assert len(sent_batches[-1]) == 2

    scrolled = local_device_control.interact_with_local_app(
        "owner", "app", action="scroll", x=100, y=120,
        direction="down", amount=2,
    )
    assert scrolled == {
        "status": "scrolled",
        "x": 100,
        "y": 120,
        "direction": "down",
        "amount": 2,
    }
    assert fake_user32.cursor == (150, 180)
    assert sent_batches[-1][0].mi.dwFlags == local_device_control._MOUSEEVENTF_WHEEL
    assert sent_batches[-1][0].mi.mouseData == (-240) & 0xFFFFFFFF

    with pytest.raises(BadRequestError, match="inside the app client area"):
        local_device_control.interact_with_local_app(
            "owner", "app", action="click", x=400, y=0
        )
    with pytest.raises(BadRequestError, match="Scroll coordinates"):
        local_device_control.interact_with_local_app(
            "owner", "app", action="scroll", x=400, y=0,
            direction="down",
        )
    with pytest.raises(BadRequestError, match="amount from 1 to 10"):
        local_device_control.interact_with_local_app(
            "owner", "app", action="scroll", x=0, y=0,
            direction="down", amount=11,
        )
    with pytest.raises(BadRequestError, match="Unsupported key"):
        local_device_control.interact_with_local_app(
            "owner", "app", action="key", key="ALT+F4"
        )


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="Local executable validation requires Windows.",
)
def test_local_app_executable_registration_requires_existing_exe(tmp_path):
    executable = tmp_path / "trusted.exe"
    executable.write_bytes(b"test executable placeholder")
    assert local_device_control.validate_executable_path(str(executable)) == str(executable)

    with pytest.raises(BadRequestError, match="absolute path to a Windows .exe"):
        local_device_control.validate_executable_path(str(tmp_path / "notes.txt"))

    with pytest.raises(BadRequestError, match="could not be found"):
        local_device_control.validate_executable_path(str(tmp_path / "missing.exe"))
