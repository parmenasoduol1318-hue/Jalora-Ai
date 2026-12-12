import base64
import logging
from datetime import timedelta
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import select

from app.config import get_settings
from app.database.session import SessionLocal
from app.models.device import DeviceConnection, DeviceScreenCommand
from app.models.user import User, utcnow
from app.services import artifacts, browser_evidence


def test_android_health_and_target_pair_review_contract(
    client, auth_headers, caplog
):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    owner_headers = auth_headers("android-pair-contract@test.com")
    created = client.post(
        "/api/devices/pair-requests",
        headers=owner_headers,
        json={
            "name": "Android acceptance phone",
            "platform": "android",
            "scopes": ["remote.screen.control"],
            "consent_confirmed": True,
        },
    )
    assert created.status_code == 200, created.text
    pair = created.json()
    assert pair["scopes"] == ["remote.screen.control"]
    fragment = parse_qs(urlsplit(pair["pairing_url"]).fragment)
    request_id = fragment["pair_request_id"][0]
    code = fragment["pair_code"][0]

    reviewed = client.post(
        f"/api/devices/pair-requests/{request_id}/target",
        json={"pairing_code": code},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "pending"
    assert reviewed.json()["platform"] == "android"
    assert reviewed.json()["scopes"] == ["remote.screen.control"]
    assert reviewed.json()["requested_by"] == "android-pair-contract@test.com"
    assert client.get("/api/devices", headers=owner_headers).json() == []

    wrong_code = "never-log-this-invalid-pairing-code"
    with caplog.at_level(logging.WARNING, logger="jalora"):
        invalid = client.post(
            f"/api/devices/pair-requests/{request_id}/target",
            json={"pairing_code": wrong_code},
        )
    assert invalid.status_code == 403
    assert invalid.json()["error"]["code"] == "DEVICE_PAIR_CODE_INVALID"
    assert "method=POST" in caplog.text
    assert f"/api/devices/pair-requests/{request_id}/target" in caplog.text
    assert "status=403" in caplog.text
    assert "DEVICE_PAIR_CODE_INVALID" in caplog.text
    assert wrong_code not in caplog.text


def _pair_request(client, headers, name="My phone"):
    return client.post(
        "/api/devices/pair-requests",
        headers=headers,
        json={
            "name": name,
            "platform": "android",
            "scopes": ["remote.browser.open_url"],
            "consent_confirmed": True,
        },
    )


def test_target_must_approve_pair_request_before_device_is_created(client, auth_headers):
    owner_headers = auth_headers("remote-pair-owner@test.com")
    response = _pair_request(client, owner_headers)

    assert response.status_code == 200, response.text
    pair = response.json()
    code = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_code"][0]
    request_id = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_request_id"][0]
    assert pair["status"] == "pending"

    pending = client.get(
        f"/api/devices/pair-requests/{request_id}", headers=owner_headers
    )
    assert pending.status_code == 200
    assert pending.json()["scopes"] == ["remote.browser.open_url"]

    other_user = auth_headers("remote-pair-other@test.com")
    assert client.get(
        f"/api/devices/pair-requests/{request_id}", headers=other_user
    ).status_code == 404
    assert client.get("/api/devices", headers=owner_headers).json() == []

    target_lookup = client.post(
        f"/api/devices/pair-requests/{request_id}/target",
        json={"pairing_code": code},
    )
    assert target_lookup.status_code == 200, target_lookup.text
    assert target_lookup.json()["name"] == "My phone"
    approved = client.post(
        f"/api/devices/pair-requests/{request_id}/approve",
        json={"confirm": True, "pairing_code": code},
    )
    assert approved.status_code == 200, approved.text
    data = approved.json()
    token = data["device_token"]
    with SessionLocal() as db:
        persisted = db.get(DeviceConnection, data["device"]["id"])
        assert persisted is not None
        assert persisted.token_hash == sha256(token.encode()).hexdigest()
    assert data["device"]["status"] == "active"
    assert data["device"]["scopes"] == ["remote.browser.open_url"]
    assert data["pair_request"]["status"] == "approved"
    assert data["pair_request"]["approved_device_id"] == data["device"]["id"]
    assert sha256(token.encode()).hexdigest() != token
    assert client.post(
        f"/api/devices/pair-requests/{request_id}/approve",
        json={"confirm": True, "pairing_code": code},
    ).status_code == 409


def test_paired_device_can_read_only_authorized_browser_evidence(
    client, auth_headers,
):
    owner_headers = auth_headers("browser-evidence-device@test.com")
    pair_response = client.post(
        "/api/devices/pair-requests",
        headers=owner_headers,
        json={
            "name": "Evidence phone",
            "platform": "android",
            "scopes": ["browser.evidence.read"],
            "consent_confirmed": True,
        },
    )
    assert pair_response.status_code == 200, pair_response.text
    pair = pair_response.json()
    fragment = parse_qs(urlsplit(pair["pairing_url"]).fragment)
    request_id = fragment["pair_request_id"][0]
    code = fragment["pair_code"][0]
    approved = client.post(
        f"/api/devices/pair-requests/{request_id}/approve",
        json={"confirm": True, "pairing_code": code},
    )
    assert approved.status_code == 200, approved.text
    device_headers = {
        "Authorization": f"Bearer {approved.json()['device_token']}",
    }

    with SessionLocal() as db:
        user_id = db.scalar(
            select(User.id).where(User.email == "browser-evidence-device@test.com")
        )
    assert user_id
    image_path = artifacts.new_artifact_path(user_id, "device_evidence", "png")
    image_path.write_bytes(b"genuine-screenshot-bytes")
    info = artifacts.artifact_info(
        user_id,
        image_path,
        kind="screenshot",
        mime="image/png",
        title="Authenticated page",
    )
    browser_evidence.save_browser_evidence(
        user_id=user_id,
        task_id=None,
        run_id=None,
        kind="screenshot",
        source_url="https://example.com/private?access_token=should-not-leak",
        page_title="Authenticated page",
        artifact_url=info["url"],
        extracted_text="Visible account page text",
    )

    response = client.get(
        "/api/devices/browser-evidence/target",
        headers=device_headers,
    )
    assert response.status_code == 200, response.text
    item = response.json()["items"][0]
    assert item["source_url"] == "https://example.com/private?access_token=%5Bredacted%5D"
    assert item["extracted_text"] == "Visible account page text"
    assert "should-not-leak" not in response.text
    screenshot = client.get(item["screenshot_url"], headers=device_headers)
    assert screenshot.status_code == 200
    assert screenshot.content == b"genuine-screenshot-bytes"

    owner_items = client.get("/api/browser/evidence", headers=owner_headers).json()
    assert len(owner_items) == 1
    outsider_headers = auth_headers("browser-evidence-device-outsider@test.com")
    assert client.get(
        "/api/browser/evidence", headers=outsider_headers,
    ).json() == []


def test_pairing_url_uses_configured_frontend_origin(
    client, auth_headers, monkeypatch
):
    monkeypatch.setenv(
        "JALORA_PUBLIC_BASE_URL", "https://jalora-ai.onrender.com"
    )
    monkeypatch.setenv(
        "JALORA_FRONTEND_BASE_URL", "https://jalora-ai.vercel.app"
    )
    get_settings.cache_clear()
    try:
        response = _pair_request(
            client, auth_headers("remote-pair-url@test.com")
        )
        assert response.status_code == 200, response.text
        pairing_url = response.json()["pairing_url"]
        assert urlsplit(pairing_url).scheme == "https"
        assert urlsplit(pairing_url).netloc == "jalora-ai.vercel.app"
        assert urlsplit(pairing_url).path == "/device-companion"
        assert parse_qs(urlsplit(pairing_url).fragment)["pair_code"]
    finally:
        get_settings.cache_clear()


def test_remote_url_action_requires_target_approval_and_reports_open_handoff(
    client, auth_headers
):
    owner_headers = auth_headers("remote-url-owner@test.com")
    pair = _pair_request(client, owner_headers, name="Music phone").json()
    code = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_code"][0]
    request_id = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_request_id"][0]
    approved_pair = client.post(
        f"/api/devices/pair-requests/{request_id}/approve",
        json={"confirm": True, "pairing_code": code},
    )
    assert approved_pair.status_code == 200
    device = approved_pair.json()["device"]
    device_headers = {
        "Authorization": f"Bearer {approved_pair.json()['device_token']}"
    }

    not_confirmed = client.post(
        f"/api/devices/{device['id']}/remote-commands",
        headers=owner_headers,
        json={"url": "https://www.youtube.com/results?search_query=Unanijua", "confirm": False},
    )
    assert not_confirmed.status_code == 400

    created = client.post(
        f"/api/devices/{device['id']}/remote-commands",
        headers=owner_headers,
        json={"url": "https://www.youtube.com/results?search_query=Unanijua", "confirm": True},
    )
    assert created.status_code == 202, created.text
    pending = created.json()
    assert pending["status"] == "paused_approval"
    approved = client.post(
        f"/api/approvals/{pending['approval']['id']}/approve",
        headers=owner_headers,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "completed"
    command = client.get(
        "/api/devices/remote-command-history", headers=owner_headers
    ).json()[0]
    assert command["status"] == "pending"

    target_queue = client.get(
        "/api/devices/remote-commands/target", headers=device_headers
    )
    assert [row["id"] for row in target_queue.json()] == [command["id"]]

    decision = client.post(
        f"/api/devices/remote-commands/{command['id']}/decision",
        headers=device_headers,
        json={"approve": True},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == "approved"
    destination = urlsplit(decision.json()["url"])
    assert destination.hostname == "www.youtube.com"
    assert parse_qs(destination.query)["search_query"] == ["Unanijua"]

    opened = client.post(
        f"/api/devices/remote-commands/{command['id']}/opened",
        headers=device_headers,
        json={"opened": True},
    )
    assert opened.status_code == 200
    assert opened.json()["status"] == "opened"
    assert client.post(
        f"/api/devices/remote-commands/{command['id']}/decision",
        headers=device_headers,
        json={"approve": True},
    ).status_code == 409
    assert client.post(
        f"/api/devices/remote-commands/{command['id']}/opened",
        headers=device_headers,
        json={"opened": True},
    ).status_code == 409
    history = client.get(
        "/api/devices/remote-command-history", headers=owner_headers
    )
    assert history.json()[0]["status"] == "opened"
    revoked = client.delete(f"/api/devices/{device['id']}", headers=owner_headers)
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    assert client.get(
        "/api/devices/remote-commands/target", headers=device_headers
    ).status_code == 401


def test_android_screen_command_uses_pairing_scope_without_per_action_approval(
    client, auth_headers
):
    owner_headers = auth_headers("remote-screen-owner@test.com")
    pair = client.post(
        "/api/devices/pair-requests",
        headers=owner_headers,
        json={
            "name": "Android phone",
            "platform": "android",
            "scopes": ["remote.screen.control"],
            "consent_confirmed": True,
        },
    )
    assert pair.status_code == 200, pair.text
    pairing = pair.json()
    code = parse_qs(urlsplit(pairing["pairing_url"]).fragment)["pair_code"][0]
    request_id = pairing["id"]
    approved_pair = client.post(
        f"/api/devices/pair-requests/{request_id}/approve",
        json={"confirm": True, "pairing_code": code},
    )
    assert approved_pair.status_code == 200, approved_pair.text
    device = approved_pair.json()["device"]
    device_headers = {
        "Authorization": f"Bearer {approved_pair.json()['device_token']}"
    }

    unconfirmed = client.post(
        f"/api/devices/{device['id']}/screen-commands",
        headers=owner_headers,
        json={"action": "inspect", "confirm": False},
    )
    assert unconfirmed.status_code == 202, unconfirmed.text
    assert unconfirmed.json()["status"] == "queued"
    unconfirmed_click = client.post(
        f"/api/devices/{device['id']}/screen-commands",
        headers=owner_headers,
        json={"action": "click", "x": 40, "y": 60, "confirm": False},
    )
    assert unconfirmed_click.status_code == 400
    assert (
        unconfirmed_click.json()["error"]["code"]
        == "SCREEN_ACTION_CONFIRMATION_REQUIRED"
    )
    missing_coordinates = client.post(
        f"/api/devices/{device['id']}/screen-commands",
        headers=owner_headers,
        json={"action": "click", "confirm": True},
    )
    assert missing_coordinates.status_code == 400

    history = client.get(
        "/api/devices/screen-command-history", headers=owner_headers
    )
    assert history.status_code == 200
    command = history.json()[0]
    assert command["action"] == "inspect"
    assert command["status"] == "queued"
    assert command["retry_count"] == 0
    assert "payload" not in command

    target_queue = client.get(
        "/api/devices/screen-commands/target", headers=device_headers
    )
    assert [item["id"] for item in target_queue.json()] == [command["id"]]
    assert target_queue.json()[0]["payload"] == {}
    assert target_queue.json()[0]["retry_count"] == 1
    worker_id = "android-worker-session-test-001"
    decision = client.post(
        f"/api/devices/screen-commands/{command['id']}/decision",
        headers=device_headers,
        json={"approve": True, "worker_id": worker_id},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json() == {
        "status": "delivered",
        "action": "inspect",
        "payload": {},
    }
    assert client.post(
        f"/api/devices/screen-commands/{command['id']}/decision",
        headers=device_headers,
        json={"approve": True, "worker_id": worker_id},
    ).json()["status"] == "delivered"
    assert client.get(
        f"/api/devices/screen-commands/{command['id']}",
        headers=owner_headers,
    ).json()["status"] == "delivered"
    premature_result = client.post(
        f"/api/devices/screen-commands/{command['id']}/result",
        headers=device_headers,
        json={
            "success": True,
            "result_text": "The command was delivered.",
            "worker_id": worker_id,
        },
    )
    assert premature_result.status_code == 409

    replacement_worker = "android-worker-session-replacement"
    still_leased = client.post(
        f"/api/devices/screen-commands/{command['id']}/decision",
        headers=device_headers,
        json={"approve": True, "worker_id": replacement_worker},
    )
    assert still_leased.status_code == 409
    with SessionLocal() as db:
        stored_command = db.get(DeviceScreenCommand, command["id"])
        assert stored_command is not None
        stored_command.status = "connection_lost"
        db.commit()
    assert client.get(
        "/api/devices/screen-commands/target", headers=device_headers
    ).json()[0]["id"] == command["id"]
    reassigned = client.post(
        f"/api/devices/screen-commands/{command['id']}/decision",
        headers=device_headers,
        json={"approve": True, "worker_id": replacement_worker},
    )
    assert reassigned.status_code == 200
    assert client.post(
        f"/api/devices/screen-commands/{command['id']}/stage",
        headers=device_headers,
        json={"stage": "executing", "worker_id": worker_id},
    ).status_code == 409
    worker_id = replacement_worker

    executing = client.post(
        f"/api/devices/screen-commands/{command['id']}/stage",
        headers=device_headers,
        json={"stage": "executing", "worker_id": worker_id},
    )
    assert executing.status_code == 200
    assert executing.json()["status"] == "executing"
    with SessionLocal() as db:
        stored_command = db.get(DeviceScreenCommand, command["id"])
        assert stored_command is not None
        stored_command.status = "connection_lost"
        db.commit()
    resumed_execution_ack = client.post(
        f"/api/devices/screen-commands/{command['id']}/stage",
        headers=device_headers,
        json={"stage": "executing", "worker_id": worker_id},
    )
    assert resumed_execution_ack.status_code == 200
    assert resumed_execution_ack.json()["status"] == "executing"
    unverified_result = client.post(
        f"/api/devices/screen-commands/{command['id']}/result",
        headers=device_headers,
        json={
            "success": True,
            "result_text": "The command was executing.",
            "worker_id": worker_id,
        },
    )
    assert unverified_result.status_code == 409
    verifying = client.post(
        f"/api/devices/screen-commands/{command['id']}/stage",
        headers=device_headers,
        json={"stage": "verifying", "worker_id": worker_id},
    )
    assert verifying.status_code == 200
    assert verifying.json()["status"] == "verifying"

    completed = client.post(
        f"/api/devices/screen-commands/{command['id']}/result",
        headers=device_headers,
        json={
            "success": True,
            "result_text": "Settings\nWi-Fi",
            "worker_id": worker_id,
        },
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    owner_result = client.get(
        f"/api/devices/screen-commands/{command['id']}",
        headers=owner_headers,
    )
    assert owner_result.status_code == 200
    assert owner_result.json()["result_text"] == "Settings\nWi-Fi"
    assert client.get(
        f"/api/devices/screen-commands/{command['id']}",
        headers=owner_headers,
    ).json()["result_text"] is None

    other_user = auth_headers("remote-screen-other@test.com")
    assert client.get(
        f"/api/devices/screen-commands/{command['id']}",
        headers=other_user,
    ).status_code == 404

    launch_request = client.post(
        f"/api/devices/{device['id']}/screen-commands",
        headers=owner_headers,
        json={
            "action": "launch_app",
            "app_name": "WhatsApp",
            "confirm": True,
        },
    )
    assert launch_request.status_code == 202, launch_request.text
    assert launch_request.json()["status"] == "queued"
    launch_queue = client.get(
        "/api/devices/screen-commands/target", headers=device_headers
    )
    pending_launch = next(
        item for item in launch_queue.json() if item["action"] == "launch_app"
    )
    assert pending_launch["payload"] == {"app_name": "WhatsApp"}
    launch_command = next(
        item
        for item in client.get(
            "/api/devices/screen-command-history", headers=owner_headers
        ).json()
        if item["action"] == "launch_app"
    )
    launch_decision = client.post(
        f"/api/devices/screen-commands/{launch_command['id']}/decision",
        headers=device_headers,
        json={"approve": True, "worker_id": worker_id},
    )
    assert launch_decision.status_code == 200
    assert launch_decision.json()["payload"] == {"app_name": "WhatsApp"}
    assert launch_decision.json()["status"] == "delivered"
    launch_execution = client.post(
        f"/api/devices/screen-commands/{launch_command['id']}/stage",
        headers=device_headers,
        json={"stage": "executing", "worker_id": worker_id},
    )
    assert launch_execution.status_code == 200
    with SessionLocal() as db:
        stored_command = db.get(DeviceScreenCommand, launch_command["id"])
        assert stored_command is not None
        assert stored_command.payload == {}

    failed_click = client.post(
        f"/api/devices/{device['id']}/screen-commands",
        headers=owner_headers,
        json={"action": "click", "x": 40, "y": 60, "confirm": True},
    )
    assert failed_click.status_code == 202
    click_command_id = failed_click.json()["id"]
    click_decision = client.post(
        f"/api/devices/screen-commands/{click_command_id}/decision",
        headers=device_headers,
        json={"approve": True, "worker_id": worker_id},
    )
    assert click_decision.status_code == 200
    for stage in ("executing", "verifying"):
        stage_result = client.post(
            f"/api/devices/screen-commands/{click_command_id}/stage",
            headers=device_headers,
            json={"stage": stage, "worker_id": worker_id},
        )
        assert stage_result.status_code == 200
    failure_reason = (
        "The screen did not change after the click; execution is unverified."
    )
    failed_result = client.post(
        f"/api/devices/screen-commands/{click_command_id}/result",
        headers=device_headers,
        json={
            "success": False,
            "result_text": failure_reason,
            "worker_id": worker_id,
        },
    )
    assert failed_result.status_code == 200
    failed_history = client.get(
        "/api/devices/screen-command-history", headers=owner_headers
    ).json()
    failed_click_history = next(
        row for row in failed_history if row["id"] == click_command_id
    )
    assert failed_click_history["status"] == "failed"
    assert failed_click_history["last_error"] == failure_reason
    for action, payload in (
        ("long_press", {"x": 40, "y": 60}),
        ("swipe", {"x": 120, "y": 80, "direction": "left", "amount": 2}),
        ("back", {}),
        ("switch_app", {}),
        ("notifications", {}),
        ("quick_settings", {}),
        ("brightness", {"brightness": 55}),
    ):
        accepted = client.post(
            f"/api/devices/{device['id']}/screen-commands",
            headers=owner_headers,
            json={"action": action, "confirm": True, **payload},
        )
        assert accepted.status_code == 202, accepted.text
        assert accepted.json()["action"] == action
    missing_brightness = client.post(
        f"/api/devices/{device['id']}/screen-commands",
        headers=owner_headers,
        json={"action": "brightness", "confirm": True},
    )
    assert missing_brightness.status_code == 400
    assert (
        missing_brightness.json()["error"]["code"] == "INVALID_SCREEN_ACTION"
    )


def test_android_device_heartbeat_distinguishes_pairing_and_reachability(
    client, auth_headers
):
    owner_headers = auth_headers("android-heartbeat@test.com")
    pair = client.post(
        "/api/devices/pair-requests",
        headers=owner_headers,
        json={
            "name": "Heartbeat phone",
            "platform": "android",
            "scopes": ["remote.screen.control"],
            "consent_confirmed": True,
        },
    ).json()
    code = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_code"][0]
    paired = client.post(
        f"/api/devices/pair-requests/{pair['id']}/approve",
        json={"confirm": True, "pairing_code": code},
    ).json()
    device_id = paired["device"]["id"]
    device_headers = {"Authorization": f"Bearer {paired['device_token']}"}

    listed = client.get("/api/devices", headers=owner_headers).json()[0]
    assert listed["registration_status"] == "paired"
    assert listed["connectivity"] == "unknown"

    heartbeat = client.post("/api/devices/heartbeat", headers=device_headers)
    assert heartbeat.status_code == 200
    assert heartbeat.json()["device_id"] == device_id
    assert heartbeat.json()["reachability"] == "online"
    assert client.get("/api/devices", headers=owner_headers).json()[0][
        "connectivity"
    ] == "online"

    with SessionLocal() as db:
        device = db.get(DeviceConnection, device_id)
        assert device is not None
        device.last_seen_at = utcnow() - timedelta(seconds=91)
        db.commit()
    stale = client.get("/api/devices", headers=owner_headers).json()[0]
    assert stale["registration_status"] == "paired"
    assert stale["connectivity"] == "offline"
    assert stale["last_seen_at"] is not None
    restored = client.post("/api/devices/heartbeat", headers=device_headers)
    assert restored.status_code == 200
    assert client.get("/api/devices", headers=owner_headers).json()[0][
        "connectivity"
    ] == "online"


def test_android_screen_poll_liveness_is_separate_from_heartbeat(
    client, auth_headers,
):
    owner_headers = auth_headers("android-poller-liveness@test.com")
    pair = client.post(
        "/api/devices/pair-requests",
        headers=owner_headers,
        json={
            "name": "Poller phone",
            "platform": "android",
            "scopes": ["remote.screen.control"],
            "consent_confirmed": True,
        },
    ).json()
    code = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_code"][0]
    paired = client.post(
        f"/api/devices/pair-requests/{pair['id']}/approve",
        json={"confirm": True, "pairing_code": code},
    ).json()
    device_token = paired["device_token"]
    device_headers = {"Authorization": f"Bearer {device_token}"}

    heartbeat = client.post("/api/devices/heartbeat", headers=device_headers)
    assert heartbeat.status_code == 200
    status = client.get("/api/devices", headers=owner_headers).json()[0]
    assert status["connectivity"] == "online"
    assert status["screen_control_status"] == "not_checking_in"
    assert status["screen_poller_seen_at"] is None

    polled = client.get(
        "/api/devices/screen-commands/target",
        headers=device_headers,
    )
    assert polled.status_code == 200
    assert polled.json() == []
    status = client.get("/api/devices", headers=owner_headers).json()[0]
    assert status["screen_control_status"] == "available"
    assert status["screen_poller_seen_at"] is not None


def test_android_screen_inspection_accepts_bounded_jpeg_once_and_clears_it(
    client, auth_headers
):
    owner_headers = auth_headers("android-screen-image@test.com")
    pair = client.post(
        "/api/devices/pair-requests",
        headers=owner_headers,
        json={
            "name": "Screenshot phone",
            "platform": "android",
            "scopes": ["remote.screen.control"],
            "consent_confirmed": True,
        },
    ).json()
    code = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_code"][0]
    paired = client.post(
        f"/api/devices/pair-requests/{pair['id']}/approve",
        json={"confirm": True, "pairing_code": code},
    ).json()
    device_headers = {"Authorization": f"Bearer {paired['device_token']}"}

    created = client.post(
        f"/api/devices/{paired['device']['id']}/screen-commands",
        headers=owner_headers,
        json={"action": "inspect"},
    )
    assert created.status_code == 202, created.text
    command_id = created.json()["id"]
    worker_id = "android-screen-image-worker-001"
    delivered = client.post(
        f"/api/devices/screen-commands/{command_id}/decision",
        headers=device_headers,
        json={"approve": True, "worker_id": worker_id},
    )
    assert delivered.status_code == 200
    for stage in ("executing", "verifying"):
        response = client.post(
            f"/api/devices/screen-commands/{command_id}/stage",
            headers=device_headers,
            json={"stage": stage, "worker_id": worker_id},
        )
        assert response.status_code == 200

    jpeg = b"\xff\xd8minimal-jpeg\xff\xd9"
    encoded = base64.b64encode(jpeg).decode("ascii")
    completed = client.post(
        f"/api/devices/screen-commands/{command_id}/result",
        headers=device_headers,
        json={
            "success": True,
            "result_text": "Visible home screen.",
            "screen_image_base64": encoded,
            "worker_id": worker_id,
        },
    )
    assert completed.status_code == 200, completed.text

    with SessionLocal() as db:
        stored = db.get(DeviceScreenCommand, command_id)
        assert stored is not None
        assert stored.screen_image_base64 == encoded

    result = client.get(
        f"/api/devices/screen-commands/{command_id}",
        headers=owner_headers,
    )
    assert result.status_code == 200
    assert result.json()["result_text"] == "Visible home screen."
    assert "screen_image_base64" not in result.json()
    with SessionLocal() as db:
        stored = db.get(DeviceScreenCommand, command_id)
        assert stored is not None
        assert stored.screen_image_base64 is None


def test_screen_control_scope_is_android_only(client, auth_headers):
    headers = auth_headers("remote-screen-platform@test.com")
    response = client.post(
        "/api/devices/pair-requests",
        headers=headers,
        json={
            "name": "iPhone",
            "platform": "ios",
            "scopes": ["remote.screen.control"],
            "consent_confirmed": True,
        },
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "REMOTE_SCREEN_PLATFORM_UNSUPPORTED"


def test_device_pairing_request_requires_user_consent(client, auth_headers):
    headers = auth_headers("remote-pair-consent@test.com")
    response = client.post(
        "/api/devices/pair-requests",
        headers=headers,
        json={
            "name": "My tablet",
            "platform": "android",
            "scopes": ["remote.browser.open_url"],
            "consent_confirmed": False,
        },
    )
    assert response.status_code == 400


def test_current_ios_browser_can_be_registered_as_a_paired_device(client, auth_headers):
    headers = auth_headers("remote-pair-ios@test.com")
    response = client.post(
        "/api/devices/pair-requests",
        headers=headers,
        json={
            "name": "Current iOS device",
            "platform": "ios",
            "scopes": ["remote.browser.open_url"],
            "consent_confirmed": True,
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["platform"] == "ios"
    assert response.json()["status"] == "pending"


def test_target_pairing_code_is_required_and_target_need_not_sign_in(
    client, auth_headers
):
    owner_headers = auth_headers("remote-pair-code-owner@test.com")
    pair = _pair_request(client, owner_headers).json()
    request_id = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_request_id"][0]
    code = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_code"][0]

    denied = client.post(
        f"/api/devices/pair-requests/{request_id}/target",
        json={"pairing_code": "wrong-code-that-is-long-enough"},
    )
    assert denied.status_code == 403

    rejected = client.post(
        f"/api/devices/pair-requests/{request_id}/reject",
        json={"pairing_code": code},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"


def test_remote_url_command_rejects_private_destinations(client, auth_headers):
    owner_headers = auth_headers("remote-url-private-owner@test.com")
    pair = _pair_request(client, owner_headers).json()
    code = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_code"][0]
    request_id = parse_qs(urlsplit(pair["pairing_url"]).fragment)["pair_request_id"][0]
    device = client.post(
        f"/api/devices/pair-requests/{request_id}/approve",
        json={"confirm": True, "pairing_code": code},
    ).json()["device"]

    response = client.post(
        f"/api/devices/{device['id']}/remote-commands",
        headers=owner_headers,
        json={"url": "http://127.0.0.1/admin", "confirm": True},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REMOTE_URL"


def test_legacy_device_creation_cannot_skip_target_remote_approval(client, auth_headers):
    headers = auth_headers("remote-legacy-create@test.com")
    response = client.post(
        "/api/devices",
        headers=headers,
        json={
            "name": "Unapproved phone",
            "platform": "android",
            "scopes": ["remote.browser.open_url"],
            "consent_confirmed": True,
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "TARGET_DEVICE_APPROVAL_REQUIRED"


def test_remote_device_command_tool_is_confirmation_gated_and_routed():
    from app.tools import device_tools
    from app.tools.base import PermissionLevel
    from app.tools.routing import route_request

    spec = next(
        item for item in device_tools.registry.all()
        if item.name == "request_remote_url"
    )
    assert spec.permission == PermissionLevel.CONFIRM

    routing = route_request(
        "On my phone, play Unanijua by Bahati on YouTube."
    )
    assert "remote_device_control" in routing.signals
    assert "request_remote_url" in (routing.tool_names or [])
    assert not {"search_hotels", "book_hotel"} & set(routing.tool_names or [])
