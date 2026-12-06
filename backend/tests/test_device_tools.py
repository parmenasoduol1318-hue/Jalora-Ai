from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from app.context import ToolContext, set_tool_context
from app.tools import device_tools
from app.tools.base import PermissionLevel


@pytest.mark.asyncio
async def test_open_local_app_uses_start_search_without_integrations_entry(monkeypatch):
    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=list)

    launched = []
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    monkeypatch.setattr(device_tools.sys, "platform", "win32")
    monkeypatch.setattr(
        device_tools.local_device_control,
        "launch_app_from_start_menu",
        lambda *args: launched.append(args) or {
            "status": "started",
            "process_id": 123,
            "window_process_id": 123,
            "window_handle": 456,
        },
    )
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        expected_app_id = device_tools._local_app_identity("Notepad")[0]
        result = await device_tools.open_local_app(" Notepad ")
    finally:
        set_tool_context(None)

    assert result.success
    assert result.data == {
        "app": "Notepad",
        "status": "started",
        "process_id": 123,
        "window_process_id": 123,
        "window_handle": 456,
    }
    assert launched == [
        ("user-1", expected_app_id, "Notepad")
    ]


@pytest.mark.asyncio
async def test_open_local_app_rejects_control_characters(monkeypatch):
    monkeypatch.setattr(device_tools.sys, "platform", "win32")
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.open_local_app("Notepad\nEnter")
    finally:
        set_tool_context(None)

    assert not result.success
    assert result.error is not None
    assert result.error.code == "INVALID_APP_NAME"


@pytest.mark.asyncio
async def test_open_local_app_uses_paired_android_on_non_windows_backend(monkeypatch):
    device = SimpleNamespace(
        id="phone-1",
        name="My Android",
        platform="android",
        status="active",
        scopes=["android.apps.launch", "android.screen.read"],
        last_seen_at=datetime.now(timezone.utc),
        last_command_poll_at=datetime.now(timezone.utc),
    )

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=lambda: [device])

    queued = []

    async def queue_android_action(device_id, action, **arguments):
        queued.append((device_id, action, arguments))
        return device_tools.ToolResult.ok(
            "Android action queued.",
            {"command_id": f"command-{len(queued)}"},
        )

    async def wait_for_action(_queued, *, device_name, action):
        result_text = "WhatsApp\nChats" if action == "android.screen.inspect" else ""
        return device_tools.ToolResult.ok(
            f"Android completed '{action}' on {device_name}.",
            {"result_text": result_text},
        )

    monkeypatch.setattr(device_tools.sys, "platform", "linux")
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    monkeypatch.setattr(
        device_tools, "request_remote_android_action", queue_android_action
    )
    monkeypatch.setattr(
        device_tools, "_wait_for_android_protocol_action", wait_for_action
    )
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.open_local_app("  WhatsApp  ")
    finally:
        set_tool_context(None)

    assert result.success
    assert result.data["screen_text"] == "WhatsApp\nChats"
    assert queued == [
        ("phone-1", "android.launcher.open", {"app_name": "WhatsApp"}),
        ("phone-1", "android.screen.inspect", {}),
    ]


@pytest.mark.asyncio
async def test_open_android_app_does_not_queue_when_only_heartbeat_is_recent(
    monkeypatch,
):
    device = SimpleNamespace(
        id="phone-1",
        name="My Android",
        platform="android",
        status="active",
        scopes=["android.apps.launch", "android.screen.read"],
        last_seen_at=datetime.now(timezone.utc),
        last_command_poll_at=None,
    )

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=lambda: [device])

    async def should_not_queue(**_kwargs):
        raise AssertionError("An app command must not be queued without a live poller.")

    monkeypatch.setattr(device_tools.sys, "platform", "linux")
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    monkeypatch.setattr(
        device_tools, "request_remote_android_action", should_not_queue
    )
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.open_paired_android_app("WhatsApp")
    finally:
        set_tool_context(None)

    assert not result.success
    assert result.error is not None
    assert result.error.code == "ANDROID_COMMAND_POLLER_UNAVAILABLE"
    assert "No app-launch command was queued" in result.error.details


@pytest.mark.asyncio
async def test_open_android_app_uses_user_selected_phone_when_multiple_are_online(
    monkeypatch,
):
    now = datetime.now(timezone.utc)
    devices = [
        SimpleNamespace(
            id="phone-1",
            name="Office phone",
            platform="android",
            status="active",
            scopes=["android.apps.launch", "android.screen.read"],
            last_command_poll_at=now,
        ),
        SimpleNamespace(
            id="phone-2",
            name="Personal phone",
            platform="android",
            status="active",
            scopes=["android.apps.launch", "android.screen.read"],
            last_command_poll_at=now,
        ),
    ]

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=lambda: devices)

    queued = []

    async def request_remote_android_action(device_id, action, **kwargs):
        queued.append((device_id, action, kwargs))
        return device_tools.ToolResult.ok(
            "Android action queued.",
            {"command_id": f"command-{len(queued)}"},
        )

    async def wait_for_action(_queued, *, device_name, action):
        return device_tools.ToolResult.ok(
            f"Android completed '{action}' on {device_name}.",
            {"result_text": "WhatsApp" if action == "android.screen.inspect" else ""},
        )

    monkeypatch.setattr(device_tools.sys, "platform", "linux")
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    monkeypatch.setattr(
        device_tools, "request_remote_android_action", request_remote_android_action
    )
    monkeypatch.setattr(
        device_tools, "_wait_for_android_protocol_action", wait_for_action
    )
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.open_paired_android_app(
            "WhatsApp", device_name="Personal phone"
        )
    finally:
        set_tool_context(None)

    assert result.success
    assert result.data["device_name"] == "Personal phone"
    assert [call[0] for call in queued] == ["phone-2", "phone-2"]


@pytest.mark.asyncio
async def test_open_android_app_asks_when_multiple_phones_are_available(monkeypatch):
    now = datetime.now(timezone.utc)
    devices = [
        SimpleNamespace(
            id="phone-1",
            name="Office phone",
            platform="android",
            status="active",
            scopes=["android.apps.launch", "android.screen.read"],
            last_command_poll_at=now,
        ),
        SimpleNamespace(
            id="phone-2",
            name="Personal phone",
            platform="android",
            status="active",
            scopes=["android.apps.launch", "android.screen.read"],
            last_command_poll_at=now,
        ),
    ]

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=lambda: devices)

    async def should_not_queue(**_kwargs):
        raise AssertionError("Ambiguous devices must not receive a command.")

    monkeypatch.setattr(device_tools.sys, "platform", "linux")
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    monkeypatch.setattr(
        device_tools, "request_remote_android_action", should_not_queue
    )
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.open_paired_android_app("WhatsApp")
    finally:
        set_tool_context(None)

    assert not result.success
    assert result.error is not None
    assert result.error.code == "ANDROID_DEVICE_AMBIGUOUS"
    assert "Office phone" in result.error.details
    assert "Personal phone" in result.error.details


@pytest.mark.asyncio
async def test_open_android_app_does_not_fallback_from_selected_stale_phone(
    monkeypatch,
):
    now = datetime.now(timezone.utc)
    devices = [
        SimpleNamespace(
            id="phone-1",
            name="Office phone",
            platform="android",
            status="active",
            scopes=["android.apps.launch", "android.screen.read"],
            last_command_poll_at=now,
        ),
        SimpleNamespace(
            id="phone-2",
            name="Personal phone",
            platform="android",
            status="active",
            scopes=["android.apps.launch", "android.screen.read"],
            last_command_poll_at=now - timedelta(seconds=120),
        ),
    ]

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=lambda: devices)

    async def should_not_queue(**_kwargs):
        raise AssertionError("A stale selected phone must not receive a command.")

    monkeypatch.setattr(device_tools.sys, "platform", "linux")
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    monkeypatch.setattr(
        device_tools, "request_remote_android_action", should_not_queue
    )
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.open_paired_android_app(
            "WhatsApp", device_name="Personal phone"
        )
    finally:
        set_tool_context(None)

    assert not result.success
    assert result.error is not None
    assert result.error.code == "ANDROID_COMMAND_POLLER_UNAVAILABLE"
    assert "Personal phone" in result.error.details


@pytest.mark.asyncio
async def test_android_screenshot_is_sent_to_vision_model_and_not_returned(monkeypatch):
    from app.tools import media_tools

    image = "aGVsbG8="
    seen_messages = []

    class VisionModel:
        async def ainvoke(self, messages):
            seen_messages.extend(messages)
            return SimpleNamespace(content="A visible Settings screen.")

    monkeypatch.setattr(media_tools, "_vision_model", lambda: VisionModel())
    result = device_tools.ToolResult.ok(
        "Android completed 'inspect'.",
        {
            "screen_image_base64": image,
            "result_text": "Accessibility evidence: Settings",
        },
    )

    interpreted = await device_tools._interpret_android_screen(result, image)

    assert interpreted.success
    assert interpreted.data["visual_analysis_status"] == "completed"
    assert interpreted.data["visual_analysis"] == "A visible Settings screen."
    assert "screen_image_base64" not in interpreted.data
    image_content = seen_messages[0].content[1]
    assert image_content["image_url"]["url"] == f"data:image/jpeg;base64,{image}"


@pytest.mark.asyncio
async def test_android_brightness_percentage_is_forwarded(monkeypatch):
    calls = []

    async def queue_action(device_id, action, arguments, *, required_platform):
        calls.append((device_id, action, arguments, required_platform))
        return device_tools.ToolResult.ok("queued", {})

    monkeypatch.setattr(
        device_tools, "_queue_protocol_device_action", queue_action
    )

    result = await device_tools.request_remote_android_action(
        "phone-1",
        "android.screen.set_brightness",
        progress=37,
    )

    assert result.success
    assert calls == [
        (
            "phone-1",
            "android.screen.set_brightness",
            {"percentage": 37},
            "android",
        )
    ]


@pytest.mark.asyncio
async def test_read_only_android_inspection_uses_screen_action(monkeypatch):
    observed = {}

    async def request(**kwargs):
        observed.update(kwargs)
        return device_tools.ToolResult.ok("Screen inspected.", {"result_text": "Home"})

    monkeypatch.setattr(device_tools, "request_remote_screen_action", request)
    result = await device_tools.inspect_paired_android_screen(
        device_name="My phone",
        device_id="phone-1",
    )

    assert result.success
    assert observed == {
        "action": "inspect",
        "device_name": "My phone",
        "device_id": "phone-1",
    }


@pytest.mark.asyncio
async def test_open_local_app_reports_android_pairing_requirement(monkeypatch):
    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=list)

    monkeypatch.setattr(device_tools.sys, "platform", "linux")
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.open_local_app("WhatsApp")
    finally:
        set_tool_context(None)

    assert not result.success
    assert result.error is not None
    assert result.error.code == "ANDROID_DEVICE_NOT_PAIRED"


@pytest.mark.asyncio
async def test_open_local_app_requires_android_screen_scope(monkeypatch):
    device = SimpleNamespace(
        id="phone-1",
        name="My Android",
        platform="android",
        status="active",
        scopes=["remote.browser.open_url"],
        last_seen_at=datetime.now(timezone.utc),
    )

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=lambda: [device])

    monkeypatch.setattr(device_tools.sys, "platform", "linux")
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.open_local_app("WhatsApp")
    finally:
        set_tool_context(None)

    assert not result.success
    assert result.error is not None
    assert result.error.code == "DEVICE_SCOPE_REQUIRED"


@pytest.mark.asyncio
async def test_remote_screen_action_queues_for_one_live_poller_without_heartbeat(
    monkeypatch,
):
    device = SimpleNamespace(
        id="phone-1",
        name="My Android",
        platform="android",
        status="active",
        scopes=["remote.screen.control"],
        last_seen_at=None,
        screen_poller_seen_at=datetime.now(timezone.utc),
    )
    commands = []

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=lambda: [device])

        def add(self, command):
            commands.append(command)

        def commit(self):
            return None

        def refresh(self, command):
            command.id = "command-1"

    async def finish_command(**kwargs):
        return device_tools.ToolResult.ok("Screen inspected.", kwargs)

    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    monkeypatch.setattr(
        device_tools, "_wait_for_remote_screen_action", finish_command
    )
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.request_remote_screen_action(action="inspect")
    finally:
        set_tool_context(None)

    assert result.success
    assert commands[0].device_id == "phone-1"
    assert commands[0].action == "inspect"
    assert commands[0].status == "queued"


@pytest.mark.asyncio
async def test_remote_screen_action_does_not_queue_without_a_recent_poller(
    monkeypatch,
):
    device = SimpleNamespace(
        id="phone-1",
        name="My Android",
        platform="android",
        status="active",
        scopes=["remote.screen.control"],
        last_seen_at=datetime.now(timezone.utc),
        screen_poller_seen_at=None,
    )
    commands = []

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=lambda: [device])

        def add(self, command):
            commands.append(command)

    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        result = await device_tools.request_remote_screen_action(action="inspect")
    finally:
        set_tool_context(None)

    assert not result.success
    assert result.error is not None
    assert result.error.code == "ANDROID_SCREEN_POLLER_UNAVAILABLE"
    assert "No screen command was queued" in result.error.details
    assert commands == []


@pytest.mark.asyncio
async def test_local_app_actions_share_a_stable_screen_session_id(monkeypatch):
    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def scalars(self, _statement):
            return SimpleNamespace(all=list)

    seen = []
    monkeypatch.setattr(device_tools.sys, "platform", "win32")
    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)
    monkeypatch.setattr(
        device_tools.local_device_control,
        "launch_app_from_start_menu",
        lambda *_args: {"status": "started", "process_id": 123},
    )
    monkeypatch.setattr(
        device_tools.local_device_control,
        "inspect_local_app",
        lambda *args, **kwargs: seen.append((args, kwargs)) or {
            "mode": kwargs["mode"],
            "controls": [],
            "truncated": False,
        },
    )
    set_tool_context(ToolContext(user_id="user-1"))
    try:
        expected_app_id = device_tools._local_app_identity("Notepad")[0]
        opened = await device_tools.open_local_app("  Notepad  ")
        inspected = await device_tools.inspect_local_app("notepad")
    finally:
        set_tool_context(None)

    assert opened.success
    assert inspected.success
    assert seen == [
        (
            ("user-1", expected_app_id),
            {"mode": "accessibility"},
        )
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("x", "y"),
    [(-1, 0), (0, -1), (10001, 0), (0, 10001)],
)
async def test_scroll_local_app_rejects_out_of_range_coordinates(x, y):
    result = await device_tools.scroll_local_app(
        "Approved app", x, y, "down"
    )

    assert not result.success
    assert result.error is not None
    assert result.error.code == "INVALID_APP_COORDINATES"


def test_local_app_agent_tools_require_explicit_approval():
    specs = {
        spec.name: spec
        for spec in device_tools.registry.all()
        if spec.category == "device_control"
    }

    assert {
        "open_local_app",
        "open_paired_android_app",
        "request_remote_screen_action",
        "inspect_paired_android_screen",
        "inspect_local_app",
        "click_local_app_control",
        "type_local_app_text",
        "press_local_app_key",
        "close_local_app",
    } <= specs.keys()
    expected_permissions = {
        "open_paired_android_app": PermissionLevel.AUTO,
        "request_remote_android_url": PermissionLevel.AUTO,
        "request_remote_android_action": PermissionLevel.AUTO,
        "get_remote_device_action_status": PermissionLevel.AUTO,
        "request_remote_screen_action": PermissionLevel.CONFIRM,
        "inspect_paired_android_screen": PermissionLevel.AUTO,
        "open_youtube": PermissionLevel.AUTO,
        "assist_device_message": PermissionLevel.AUTO,
        "save_device_reply_draft": PermissionLevel.AUTO,
        "delete_device_message": PermissionLevel.STRICT,
    }
    for name, permission in expected_permissions.items():
        assert specs[name].permission == permission
    assert all(
        spec.permission == PermissionLevel.CONFIRM
        for name, spec in specs.items()
        if name not in expected_permissions
    )


@pytest.mark.asyncio
async def test_remote_screen_result_returns_and_clears_screen_text(monkeypatch):
    command = SimpleNamespace(
        id="command-1",
        user_id="user-1",
        device_id="phone-1",
        status="completed",
        result_text="Inbox\nCompose",
        retry_count=1,
    )

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, _model, _command_id):
            return command

        def commit(self):
            return None

    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)

    result = await device_tools._wait_for_remote_screen_action(
        command_id="command-1",
        user_id="user-1",
        device_name="Phone",
        action="inspect",
    )

    assert result.success
    assert result.data["result_text"] == "Inbox\nCompose"
    assert command.result_text is None


@pytest.mark.asyncio
async def test_remote_screen_result_surfaces_device_failure(monkeypatch):
    command = SimpleNamespace(
        id="command-1",
        user_id="user-1",
        device_id="phone-1",
        status="failed",
        result_text="The phone is locked.",
        retry_count=1,
    )

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def get(self, _model, _command_id):
            return command

        def commit(self):
            return None

    monkeypatch.setattr(device_tools, "SessionLocal", FakeSession)

    result = await device_tools._wait_for_remote_screen_action(
        command_id="command-1",
        user_id="user-1",
        device_name="Phone",
        action="click",
    )

    assert not result.success
    assert result.error is not None
    assert result.error.code == "REMOTE_SCREEN_ACTION_FAILED"
    assert result.error.details == "The phone is locked."


@pytest.mark.asyncio
async def test_open_youtube_uses_local_default_browser(monkeypatch):
    opened = []
    monkeypatch.setattr(device_tools.sys, "platform", "win32")
    monkeypatch.setattr(
        device_tools.webbrowser,
        "open",
        lambda url, new: opened.append((url, new)) or True,
    )

    result = await device_tools.open_youtube()

    assert result.success
    assert result.data == {
        "url": "https://www.youtube.com/",
        "status": "opened",
    }
    assert opened == [("https://www.youtube.com/", 2)]


@pytest.mark.asyncio
async def test_open_youtube_reports_browser_failure(monkeypatch):
    monkeypatch.setattr(device_tools.sys, "platform", "win32")
    monkeypatch.setattr(device_tools.webbrowser, "open", lambda *_args, **_kwargs: False)

    result = await device_tools.open_youtube()

    assert not result.success
    assert result.error is not None
    assert result.error.code == "BROWSER_OPEN_FAILED"


@pytest.mark.asyncio
async def test_open_youtube_surfaces_browser_exception(monkeypatch):
    monkeypatch.setattr(device_tools.sys, "platform", "win32")

    def fail_to_open(*_args, **_kwargs):
        raise device_tools.webbrowser.Error("browser unavailable")

    monkeypatch.setattr(device_tools.webbrowser, "open", fail_to_open)

    result = await device_tools.open_youtube()

    assert not result.success
    assert result.error is not None
    assert result.error.code == "BROWSER_OPEN_FAILED"
    assert "browser unavailable" in result.error.details


@pytest.mark.asyncio
async def test_open_youtube_rejects_non_windows_hosts(monkeypatch):
    monkeypatch.setattr(device_tools.sys, "platform", "linux")

    result = await device_tools.open_youtube()

    assert not result.success
    assert result.error is not None
    assert result.error.code == "LOCAL_BROWSER_UNSUPPORTED"
