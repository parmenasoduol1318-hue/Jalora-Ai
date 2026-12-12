"""Phase C: persistent browser automation (spec §16–§19).

Covers: the 14-tool registry, the offline fake driver, navigation history
(back/forward), SSRF-safe URL handling, encrypted §18 credentials and the
secure approval sub-form flow, screenshot/download artifacts, and browser
session lifecycle. All tests run on the offline fake driver.
"""
from __future__ import annotations

import asyncio
import json
import time

import pytest
from langchain_core.messages import AIMessage
from sqlalchemy import func, select

from app.context import set_tool_context, ToolContext
from app.database.session import SessionLocal
from app.models.credential import Credential
from app.models.browser import BrowserSessionState
from app.models.user import User
from app.services import browser_driver, browser_session, credential_store
from app.services.browser_driver import DriverError, FakeDriver
from app.services.browser_session import BrowserSession
from app.tools import registry
from app.tools.base import PermissionLevel

LOGIN_URL = "https://bank.example.com/login"
ACCOUNTS_URL = "https://bank.example.com/accounts"

LOGIN_PAGE = """<html><head><title>Bank Login</title></head><body>
<a href="/accounts">Accounts</a>
<input type="text" id="user" name="username" placeholder="Username">
<input type="password" id="pass" name="password">
<input type="submit">
</body></html>"""

ACCOUNTS_PAGE = ("<html><head><title>Accounts</title></head>"
                 "<body><p>Your balance: 1000</p></body></html>")

PAGES = {LOGIN_URL: LOGIN_PAGE, ACCOUNTS_URL: ACCOUNTS_PAGE}


def _invoke(name: str, args: dict) -> dict:
    spec = registry.get(name)
    assert spec is not None, f"tool {name} is not registered"
    raw = asyncio.run(spec.tool.ainvoke(args))
    return json.loads(raw)


def _user_id(email: str = "e2e@test.com") -> str:
    """Create (or reuse) a real user row so credential FK inserts succeed."""
    from sqlalchemy import select

    from app.database.session import SessionLocal
    from app.models.user import User

    with SessionLocal() as db:
        uid = db.scalar(select(User.id).where(User.email == email))
        if uid is None:
            row = User(email=email, name="Unit User", password_hash="!")
            db.add(row)
            db.commit()
            uid = row.id
        return uid


def _run_flow(user_id: str, steps: list[tuple[str, dict]]):
    """Execute several browser tool calls in ONE event loop (session history
    survives across calls because the loop does not change)."""
    async def runner():
        session: BrowserSession | None = None
        try:
            with SessionLocal() as db:
                if db.get(User, user_id) is None:
                    db.add(User(
                        id=user_id,
                        email=f"{user_id}@browser.test",
                        name="Browser Test",
                        password_hash="!",
                    ))
                    db.commit()
            set_tool_context(ToolContext(user_id=user_id))
            out = []
            for name, args in steps:
                spec = registry.get(name)
                raw = await spec.tool.ainvoke(args)
                out.append(json.loads(raw))
            session = browser_session.get_session(user_id)
            return out, session
        finally:
            set_tool_context(None)

    return asyncio.run(runner())


def _attach(user_id: str, pages: dict[str, str]) -> BrowserSession:
    session = BrowserSession(user_id=user_id, driver=FakeDriver(pages=pages))
    browser_session.attach_session(session)
    return session


# --------------------------------------------------------------------------- #
# registry                                                                    #
# --------------------------------------------------------------------------- #
def test_browser_tools_registered_and_permission_gated():
    expected = {
        "browser_open": PermissionLevel.AUTO,
        "browser_navigate": PermissionLevel.AUTO,
        "browser_wait": PermissionLevel.AUTO,
        "browser_back": PermissionLevel.AUTO,
        "browser_forward": PermissionLevel.AUTO,
        "browser_close": PermissionLevel.NOTIFY,
        "browser_click": PermissionLevel.NOTIFY,
        "browser_type": PermissionLevel.NOTIFY,
        "browser_fill": PermissionLevel.CONFIRM,
        "browser_select": PermissionLevel.NOTIFY,
        "browser_scroll": PermissionLevel.NOTIFY,
        "browser_upload": PermissionLevel.CONFIRM,
        "browser_download": PermissionLevel.CONFIRM,
        "browser_download_click": PermissionLevel.CONFIRM,
        "browser_screenshot": PermissionLevel.AUTO,
        "browser_extract": PermissionLevel.AUTO,
    }
    for name, level in expected.items():
        spec = registry.get(name)
        assert spec is not None, f"{name} missing"
        assert spec.permission == level, name
        assert spec.category == "browser", name
        assert spec.requires_internet is (name != "browser_close"), name
    manifest = {e["name"]: e for e in registry.manifest()}
    assert manifest["browser_fill"]["permission"] == 3
    assert manifest["browser_download"]["permission"] == 3
    assert manifest["browser_download_click"]["permission"] == 3
    assert manifest["browser_screenshot"]["permission"] == 1


def test_browser_wait_is_bounded_and_waits_for_the_open_page():
    user = "u-browser-wait"
    session = _attach(user, PAGES)

    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_wait", {"seconds": 2}),
    ])

    assert out[1]["success"] is True
    assert session.driver.waits == [2000]


def test_browser_wait_rejects_unbounded_delays():
    result = asyncio.run(registry.get("browser_wait").tool.ainvoke({
        "seconds": 60,
    }))
    parsed = json.loads(result)
    assert parsed["success"] is False
    assert parsed["error"]["code"] == "INVALID_WAIT"


# --------------------------------------------------------------------------- #
# fake driver unit behaviours                                                 #
# --------------------------------------------------------------------------- #
def test_fake_driver_goto_history_and_inputs():
    async def run():
        driver = FakeDriver(pages=PAGES)
        await driver.start()
        await driver.goto(LOGIN_URL)
        assert await driver.url() == LOGIN_URL
        assert await driver.title() == "Bank Login"
        inputs = driver.inputs()
        assert {i["name"] for i in inputs} == {"username", "password"}
        await driver.click("Accounts")
        assert driver.current_url == ACCOUNTS_URL
        assert await driver.title() == "Accounts"
        await driver.wait(5000)
        assert driver.waits == [5000]
        await driver.close()
    asyncio.run(run())


def test_fake_driver_not_open_raises_structured_error():
    async def run():
        driver = FakeDriver(pages=PAGES)
        # never started -> BROWSER_NOT_OPEN, not a raw attribute error
        with pytest.raises(DriverError) as exc:
            await driver.goto("https://example.com/x")
        assert exc.value.code == "BROWSER_NOT_OPEN"
    asyncio.run(run())


# --------------------------------------------------------------------------- #
# navigation (single loop: history survives)                                   #
# --------------------------------------------------------------------------- #
def test_open_navigate_back_forward_persists_history():
    user = "u-nav"
    _attach(user, PAGES)
    out, session = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_navigate", {"url": ACCOUNTS_URL}),
        ("browser_back", {}),
        ("browser_forward", {}),
    ])
    open_res = out[0]
    assert open_res["success"] is True
    assert open_res["data"]["browser"]["url"] == LOGIN_URL
    assert open_res["data"]["browser"]["title"] == "Bank Login"

    nav = out[1]
    assert nav["data"]["browser"]["url"] == ACCOUNTS_URL
    assert nav["data"]["browser"]["can_back"] is True

    back = out[2]
    assert back["data"]["browser"]["url"] == LOGIN_URL
    assert back["data"]["browser"]["can_back"] is False
    assert back["data"]["browser"]["can_forward"] is True

    fwd = out[3]
    assert fwd["data"]["browser"]["url"] == ACCOUNTS_URL

    assert session is not None and session.history == [LOGIN_URL, ACCOUNTS_URL]


def test_back_forward_flag_misuse_is_honest_failure():
    user = "u-back"
    _attach(user, PAGES)
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_back", {}),
        ("browser_forward", {}),
    ])
    assert out[1]["success"] is False
    assert out[1]["error"]["code"] == "NO_BACK_HISTORY"
    assert out[2]["success"] is False
    assert out[2]["error"]["code"] == "NO_FORWARD_HISTORY"


def test_browser_close_releases_session():
    user = "u-close"
    _attach(user, PAGES)
    async def run():
        set_tool_context(ToolContext(user_id=user))
        spec = registry.get("browser_close")
        raw = await spec.tool.ainvoke({})
        result = json.loads(raw)
        assert result["success"] is True
        assert browser_session.get_session(user) is None
        set_tool_context(None)
    asyncio.run(run())


def test_opt_in_browser_state_is_encrypted_and_explicit_close_clears_it(monkeypatch):
    user = _user_id("browser-persistence@test.com")
    private_url = "https://bank.example.com/accounts?access_token=very-secret"
    browser_session.set_persistence_enabled(user, True)
    original_driver = FakeDriver(pages=PAGES)
    original_driver.persisted_storage_state = {
        "cookies": [{"name": "session", "value": "private-cookie-value"}],
    }
    session = BrowserSession(user_id=user, driver=original_driver)
    session.persist_across_tasks = True
    browser_session.attach_session(session)

    async def save_and_restore():
        await session.navigate(private_url)
        await browser_session.close_user_session(user, preserve_state=True)
        restored = await browser_session.open_session(user)
        return restored

    monkeypatch.setattr(
        browser_session,
        "create_driver",
        lambda: FakeDriver(pages=PAGES),
    )
    restored = asyncio.run(save_and_restore())
    with SessionLocal() as db:
        saved = db.get(BrowserSessionState, user)
        assert saved is not None and saved.enabled
        assert saved.encrypted_state
        assert "private-cookie-value" not in saved.encrypted_state
        assert "access_token=very-secret" not in saved.encrypted_state
        saved_session = json.loads(credential_store.fernet_decrypt(saved.encrypted_state))
        assert saved_session["history"] == [private_url]
    assert restored.driver.persisted_storage_state == {
        "cookies": [{"name": "session", "value": "private-cookie-value"}],
    }

    asyncio.run(browser_session.close_user_session(user))
    with SessionLocal() as db:
        saved = db.get(BrowserSessionState, user)
        assert saved is not None and saved.enabled
        assert saved.encrypted_state is None
    browser_session.set_persistence_enabled(user, False)
    with SessionLocal() as db:
        assert db.get(BrowserSessionState, user) is None


def test_browser_evidence_is_owner_scoped_and_deletable(client, auth_headers):
    owner_headers = auth_headers("browser-evidence@test.com")
    outsider_headers = auth_headers("browser-evidence-outsider@test.com")
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.email == "browser-evidence@test.com"))
    assert user_id
    _attach(user_id, PAGES)
    out, _ = _run_flow(user_id, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_extract", {"format": "text"}),
        ("browser_screenshot", {"full_page": True}),
    ])
    assert out[1]["success"] and out[2]["success"]
    evidence_id = out[2]["data"]["evidence_id"]
    listed = client.get("/api/browser/evidence", headers=owner_headers)
    assert listed.status_code == 200
    items = listed.json()
    assert len(items) == 2
    screenshot = next(item for item in items if item["id"] == evidence_id)
    assert screenshot["source_url"] == LOGIN_URL
    assert screenshot["task_status"] == "not_associated"
    assert screenshot["artifact_url"]
    assert client.get("/api/browser/evidence", headers=outsider_headers).json() == []
    assert client.get(screenshot["artifact_url"], headers=owner_headers).status_code == 200

    deleted = client.delete(
        f"/api/browser/evidence/{evidence_id}", headers=owner_headers,
    )
    assert deleted.status_code == 204
    assert client.get(screenshot["artifact_url"], headers=owner_headers).status_code == 404


def test_browser_extract_flags_human_verification_and_sanitizes_evidence_urls():
    user = "u-human-handoff"
    page = (
        "<html><head><title>Verify account</title></head><body>"
        "<p>Enter the one-time verification code from your authenticator.</p>"
        "<input id='otp' autocomplete='one-time-code'>"
        "</body></html>"
    )
    _attach(user, {LOGIN_URL: page})
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_extract", {"format": "text"}),
    ])
    assert out[1]["data"]["human_handoff"]["required"] is True
    assert "mfa" in out[1]["data"]["human_handoff"]["challenge_types"]
    from app.services.browser_evidence import sanitize_evidence_url

    assert sanitize_evidence_url(
        "https://example.com/path?access_token=secret&view=tasks#secret"
    ) == "https://example.com/path?access_token=%5Bredacted%5D&view=tasks"


def test_real_driver_aborts_private_redirect_requests():
    from types import SimpleNamespace

    driver = browser_driver.RealPlaywrightDriver()
    main_frame = object()
    driver._page = SimpleNamespace(main_frame=main_frame)

    class Request:
        url = "http://127.0.0.1:8000/admin"
        frame = main_frame

        @staticmethod
        def is_navigation_request():
            return True

    class Route:
        request = Request()
        aborted = False

        async def abort(self):
            self.aborted = True

        async def continue_(self):
            raise AssertionError("Private navigation must be aborted.")

    route = Route()

    async def run():
        await driver._guard_route(route)

    asyncio.run(run())
    assert route.aborted
    with pytest.raises(DriverError) as exc:
        driver._raise_if_navigation_blocked()
    assert exc.value.code == "BLOCKED_PRIVATE"


def test_authenticated_download_redirect_is_revalidated(monkeypatch):
    from types import SimpleNamespace

    requests = []

    class Response:
        status = 302
        headers = {"location": "http://127.0.0.1:8000/private"}

    class Request:
        async def get(self, url, **_kwargs):
            requests.append(url)
            return Response()

    driver = browser_driver.RealPlaywrightDriver()
    driver._page = SimpleNamespace(request=Request())
    monkeypatch.setattr(
        browser_driver.url_safety,
        "validate_external_url",
        lambda url, **_kwargs: "BLOCKED_PRIVATE" if "127.0.0.1" in url else None,
    )

    with pytest.raises(DriverError) as exc:
        asyncio.run(driver.download("https://files.example.com/report.pdf"))
    assert exc.value.code == "BLOCKED_PRIVATE"
    assert requests == ["https://files.example.com/report.pdf"]


def test_real_browser_local_authenticated_login_mfa_and_session_restore(
    monkeypatch, tmp_path,
):
    import http.server
    import threading
    from types import SimpleNamespace
    from urllib.parse import parse_qs

    from app.services import browser_challenges

    pytest.importorskip("playwright")

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/login":
                body = (
                    "<form method='post' action='/login'>"
                    "<input id='username' name='username'>"
                    "<input id='password' name='password' type='password'>"
                    "<button type='submit'>Sign in</button></form>"
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path == "/dashboard" and "session=authorized" in self.headers.get("Cookie", ""):
                body = (
                    "<title>Local private dashboard</title>"
                    "<h1>Authenticated dashboard</h1>"
                    "<p>Enter the one-time verification code to continue.</p>"
                    "<input id='verification' autocomplete='one-time-code'>"
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(302)
            self.send_header("Location", "/login")
            self.end_headers()

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            fields = parse_qs(body.decode())
            self.send_response(303)
            if fields.get("username") == ["authorized-user"] and fields.get("password") == ["local-secret"]:
                self.send_header("Set-Cookie", "session=authorized; Path=/; HttpOnly; SameSite=Lax")
                self.send_header("Location", "/dashboard")
            else:
                self.send_header("Location", "/login")
            self.end_headers()

        def log_message(self, _format, *_args):
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(
        browser_driver,
        "get_settings",
        lambda: SimpleNamespace(browse_allow_private=True),
    )
    driver = browser_driver.RealPlaywrightDriver()
    base_url = f"http://127.0.0.1:{server.server_port}"

    async def run():
        try:
            await driver.start()
        except DriverError as exc:
            if exc.code == "BROWSER_UNAVAILABLE":
                pytest.skip("No local Chromium/Edge browser is installed.")
            raise
        try:
            await driver.goto(f"{base_url}/login")
            await driver.fill("#username", "authorized-user")
            await driver.fill("#password", "local-secret")
            await driver.click("button[type=submit]")
            assert await driver.url() == f"{base_url}/dashboard"
            page = await driver.content()
            assert "Authenticated dashboard" in page
            handoff = browser_challenges.detect_human_handoff(page)
            assert handoff["required"] is True
            assert "mfa" in handoff["challenge_types"]

            screenshot_path = tmp_path / "authenticated-page.png"
            await driver.screenshot(str(screenshot_path), full_page=True)
            assert screenshot_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
            storage_state = await driver.storage_state()
            assert any(
                cookie["name"] == "session" and cookie["value"] == "authorized"
                for cookie in storage_state["cookies"]
            )
        finally:
            await driver.close()

        restored = browser_driver.RealPlaywrightDriver()
        try:
            await restored.start_with_storage_state(storage_state)
            await restored.goto(f"{base_url}/dashboard")
            assert "Authenticated dashboard" in await restored.content()
        finally:
            await restored.close()

    try:
        asyncio.run(run())
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


# --------------------------------------------------------------------------- #
# SSRF guard on every URL                                                     #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("url,code", [
    ("http://127.0.0.1:8000/admin", "BLOCKED_PRIVATE"),
    ("http://10.0.0.5/internal", "BLOCKED_PRIVATE"),
    ("ftp://files.example.com/x", "BLOCKED_SCHEME"),
    ("https://user:pass@example.com/", "BLOCKED_CREDENTIALS"),
    ("no-scheme.example.com", "INVALID_URL"),
])
def test_browser_urls_blocked_by_guard(url, code):
    user = "u-guard"
    _attach(user, PAGES)
    out, _ = _run_flow(user, [("browser_open", {"url": url})])
    assert out[0]["success"] is False
    assert out[0]["error"]["code"] == code
    session = browser_session.get_session(user)
    assert session is None or session.history == []  # nothing was navigated


def test_browser_navigate_and_download_blocked_too():
    user = "u-guard2"
    _attach(user, PAGES)
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_navigate", {"url": "http://192.168.1.1/x"}),
        ("browser_download", {"url": "http://localhost/x"}),
    ])
    assert out[1]["error"]["code"] == "BLOCKED_PRIVATE"
    assert out[2]["error"]["code"] == "BLOCKED_PRIVATE"


# --------------------------------------------------------------------------- #
# interaction                                                                 #
# --------------------------------------------------------------------------- #
def test_click_type_select_scroll_upload_records():
    user = "u-int"
    _attach(user, PAGES)
    out, session = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_click", {"selector": "Accounts"}),
        ("browser_open", {"url": LOGIN_URL}),  # back to the form
        ("browser_type", {"selector": "#user", "text": "type-user"}),
        ("browser_select", {"selector": "#sel", "value": "b"}),
        ("browser_scroll", {"direction": "down", "amount": 300}),
        ("browser_upload", {"selector": "input[type=file]", "path": "C:/x/y.txt"}),
    ])
    driver = session.driver if session else None
    assert driver is not None
    assert driver.clicked == ["Accounts"]
    assert ("#user", "type-user") in driver.typed
    assert ("#sel", "b") in driver.selected
    assert driver.scrolls == ["down"]
    assert ("input[type=file]", "C:/x/y.txt") in driver.uploaded
    assert ACCOUNTS_URL in driver.visited  # the click followed the link


def test_extract_text_links_and_form():
    user = "u-extract"
    _attach(user, PAGES)
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_extract", {"format": "links"}),
        ("browser_extract", {"format": "form"}),
        ("browser_navigate", {"url": ACCOUNTS_URL}),
        ("browser_extract", {"format": "text"}),
    ])
    links = out[1]["data"]
    assert links["untrusted"] is True
    assert any(l["url"] == ACCOUNTS_URL for l in links["links"])
    form = out[2]["data"]
    assert any(f["name"] == "username" for f in form["form"])
    text = out[4]["data"]
    assert text["untrusted"] is True
    assert text["title"] == "Accounts"
    assert "balance" in text["text"]


def test_extract_visible_article_cards():
    user = "u-extract-cards"
    page = (
        "<html><head><title>Results</title></head><body>"
        "<article><h2>Operator A</h2><p>Route MOMBASA - NAIROBI</p></article>"
        "</body></html>"
    )
    _attach(user, {LOGIN_URL: page})
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_extract", {"format": "cards"}),
    ])

    data = out[1]["data"]
    assert data["format"] == "cards"
    assert data["untrusted"] is True
    assert "Route MOMBASA - NAIROBI" in data["cards"][0]


def test_extract_tables_with_headers_rows_and_source_url():
    user = "u-extract-tables"
    page = (
        "<html><head><title>Plans</title></head><body>"
        "<table><caption>Service pricing</caption>"
        "<thead><tr><th>Plan</th><th>Monthly price</th></tr></thead>"
        "<tbody><tr><td>Starter</td><td>$12</td></tr></tbody></table>"
        "</body></html>"
    )
    _attach(user, {LOGIN_URL: page})
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_extract", {"format": "tables"}),
    ])

    data = out[1]["data"]
    assert data["untrusted"] is True
    assert data["url"] == LOGIN_URL
    assert data["tables"] == [{
        "caption": "Service pricing",
        "headers": ["Plan", "Monthly price"],
        "rows": [["Starter", "$12"]],
        "row_count": 1,
        "truncated": False,
    }]


def test_extract_awaits_async_real_driver_form_and_link_readers():
    user = "u-async-extract"
    session = _attach(user, PAGES)

    async def links():
        return [("Accounts", ACCOUNTS_URL)]

    async def inputs():
        return [{
            "selector": "select >> nth=0",
            "tag": "select",
            "label": "Pickup stop",
            "options": [{"label": "MOMBASA", "value": "MOMBASA"}],
        }]

    session.driver.links = links
    session.driver.inputs = inputs
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_extract", {"format": "links"}),
        ("browser_extract", {"format": "form"}),
    ])

    assert out[1]["data"]["links"] == [
        {"text": "Accounts", "url": ACCOUNTS_URL},
    ]
    assert out[2]["data"]["form"][0]["options"][0]["value"] == "MOMBASA"


def test_extract_invalid_format_fails_structured():
    user = "u-extract2"
    _attach(user, PAGES)
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_extract", {"format": "json"}),
    ])
    assert out[1]["success"] is False
    assert out[1]["error"]["code"] == "INVALID_FORMAT"


# --------------------------------------------------------------------------- #
# credentials (§18) — encrypted at rest, never exposed                        #
# --------------------------------------------------------------------------- #
def test_credential_marker_without_store_requests_credentials():
    user = _user_id("creds1@test.com")
    _attach(user, PAGES)
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_fill", {"selector": "#user", "text": "@credential:username"}),
    ])
    result = out[1]
    assert result["success"] is False
    assert result["error"]["code"] == "CREDENTIALS_NEEDED"
    assert result["data"]["domain"] == "bank.example.com"
    assert result["data"]["field"] == "username"
    assert result["data"]["workflow_state"] == "missing_information"
    assert result["data"]["required_action"] == "secure_credential_approval"
    assert result["data"]["requires_user_approval"] is True
    # the marker itself is never reflected back in the tool result
    assert "@credential" not in json.dumps(result)


def test_credential_store_encrypts_and_fill_injects_secret():
    user = _user_id("creds2@test.com")
    _attach(user, PAGES)
    with SessionLocal() as db:
        credential_store.save_credential(
            db, user_id=user, domain="bank.example.com",
            username="alice", secret="s3cret-pass",
        )
        raw = db.get(Credential, db.scalar(select(Credential.id))).secret
        assert "s3cret-pass" not in raw  # encrypted at rest
        assert raw != "s3cret-pass"

    out, session = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_fill", {"selector": "#user", "text": "@credential:username"}),
        ("browser_fill", {"selector": "#pass", "text": "@credential:password"}),
    ])
    filling = [r for r in out[1:] if r["success"]]
    assert len(filling) == 2
    # the real secret reached the browser driver but never the model result
    assert session is not None
    assert session.driver.filled == [("#user", "alice"), ("#pass", "s3cret-pass")]
    for result in out[1:]:
        blob = json.dumps(result)
        assert "s3cret-pass" not in blob
        assert "alice" not in blob
        assert "@credential:username" not in blob
        assert "credential_domain" in result["data"]
        assert result["data"]["workflow_state"] == "verification_required"
        assert result["data"]["verification_status"] == "pending"
        assert result["data"]["verification_method"] == "inspect_provider_page"

    # username/password markers with no matching domain are structured fails
    assert credential_store.get_credential(
        SessionLocal(), user_id=user, domain="other.example.com") is None


def test_credential_decrypt_error_is_structured():
    user = _user_id("creds3@test.com")
    with SessionLocal() as db:
        credential_store.save_credential(
            db, user_id=user, domain="bank.example.com",
            username="bob", secret="pw1",
        )
        row = credential_store.get_credential(
            db, user_id=user, domain="bank.example.com")
        # corrupt the token: must raise a structured error, never a stack
        row.secret = "not-a-valid-fernet-token-value"
        db.commit()
        with pytest.raises(credential_store.CredentialStoreError) as exc:
            credential_store.decrypt_row(row)
        assert exc.value.code == "CREDENTIAL_DECRYPT_FAILED"


def test_saved_credential_api_hides_secret_and_revoke_is_owner_scoped(
    client, auth_headers,
):
    owner_headers = auth_headers("credential-owner@test.com")
    other_headers = auth_headers("credential-other@test.com")
    with SessionLocal() as db:
        owner_id = db.scalar(
            select(User.id).where(User.email == "credential-owner@test.com")
        )
        saved = credential_store.save_credential(
            db, user_id=owner_id, domain="Shop.Example", username="owner",
            secret="do-not-return-this",
        )
        credential_id = saved.id

    listed = client.get("/api/browser/credentials", headers=owner_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json() == [{
        "id": credential_id,
        "domain": "shop.example",
        "username": "owner",
        "created_at": listed.json()[0]["created_at"],
        "updated_at": listed.json()[0]["updated_at"],
    }]
    assert "secret" not in listed.text
    assert "do-not-return-this" not in listed.text

    assert client.get("/api/browser/credentials", headers=other_headers).json() == []
    denied = client.delete(
        f"/api/browser/credentials/{credential_id}", headers=other_headers,
    )
    assert denied.status_code == 404
    with SessionLocal() as db:
        assert credential_store.get_credential(
            db, user_id=owner_id, domain="shop.example",
        ) is not None

    revoked = client.delete(
        f"/api/browser/credentials/{credential_id}", headers=owner_headers,
    )
    assert revoked.status_code == 204
    assert client.get("/api/browser/credentials", headers=owner_headers).json() == []


def test_website_login_can_be_connected_through_api_without_returning_secret(
    client, auth_headers,
):
    headers = auth_headers("credential-connect@test.com")
    response = client.post(
        "/api/browser/credentials",
        headers=headers,
        json={
            "domain": "https://portal.example.com",
            "username": "authorized-user",
            "secret": "user-authorized-password",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["domain"] == "portal.example.com"
    assert "secret" not in response.json()
    assert "user-authorized-password" not in response.text
    with SessionLocal() as db:
        user_id = db.scalar(
            select(User.id).where(User.email == "credential-connect@test.com")
        )
        row = credential_store.get_credential(
            db, user_id=user_id, domain="portal.example.com",
        )
        assert row is not None
        assert "user-authorized-password" not in row.secret
        assert credential_store.decrypt_row(row) == (
            "authorized-user", "user-authorized-password",
        )

    invalid = client.post(
        "/api/browser/credentials",
        headers=headers,
        json={
            "domain": "portal.example.com/settings",
            "username": "authorized-user",
            "secret": "password",
        },
    )
    assert invalid.status_code == 400


def test_browser_session_persistence_is_opt_in_and_revocable(client, auth_headers):
    headers = auth_headers("browser-persistence-api@test.com")
    enabled = client.post(
        "/api/browser/session-persistence",
        headers=headers,
        json={"enabled": True},
    )
    assert enabled.status_code == 200
    assert enabled.json()["enabled"] is True
    assert client.get("/api/browser/status", headers=headers).json()["browser"][
        "persist_across_tasks"
    ] is True
    with SessionLocal() as db:
        user_id = db.scalar(
            select(User.id).where(User.email == "browser-persistence-api@test.com")
        )
        saved = db.get(BrowserSessionState, user_id)
        assert saved is not None and saved.enabled

    disabled = client.post(
        "/api/browser/session-persistence",
        headers=headers,
        json={"enabled": False},
    )
    assert disabled.status_code == 200
    assert client.get("/api/browser/status", headers=headers).json()["browser"][
        "persist_across_tasks"
    ] is False
    with SessionLocal() as db:
        assert db.get(BrowserSessionState, user_id) is None


def test_credential_domain_normalization():
    user = _user_id("creds4@test.com")
    with SessionLocal() as db:
        credential_store.save_credential(
            db, user_id=user, domain="Bank.Example.COM:8443/",
            username="u", secret="pw",
        )
        row = credential_store.get_credential(
            db, user_id=user, domain="bank.example.com")
        assert row is not None
        assert row.domain == "bank.example.com"


def test_upload_and_download_save_artifacts():
    user = "u-art"
    _attach(user, PAGES)
    out, session = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_screenshot", {"full_page": True}),
        ("browser_download", {"url": "https://files.example.com/report.pdf"}),
    ])
    shot = out[1]
    assert shot["success"] is True
    artifact = shot["data"]["artifact"]
    assert artifact["kind"] == "screenshot"
    assert artifact["mime"] == "image/png"
    assert artifact["url"].startswith("/api/artifacts/")
    assert artifact["size_bytes"] > 0
    assert session is not None and "screenshot" in session.driver.screenshots[0]

    dl = out[2]
    assert dl["success"] is True
    dl_artifact = dl["data"]["artifact"]
    assert dl_artifact["kind"] == "download"
    assert dl_artifact["url"] != artifact["url"]
    assert session.driver.downloaded == ["https://files.example.com/report.pdf"]


def test_authenticated_download_button_saves_original_file_as_artifact():
    from app.config import get_settings

    user = "u-click-download"
    _attach(user, PAGES)
    out, session = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_download_click", {"selector": "#download-paper"}),
    ])

    result = out[1]
    assert result["success"] is True
    artifact = result["data"]["artifact"]
    assert artifact["kind"] == "download"
    assert artifact["source_file_name"] == "downloaded-file.pdf"
    assert artifact["title"] == "Downloaded downloaded-file.pdf"
    saved = get_settings().upload_dir / user / "downloads" / artifact["file_name"]
    assert saved.read_bytes() == b"fake-click-download-content"
    assert session is not None
    assert session.driver.clicked == ["#download-paper"]


def test_idle_sweep_closes_stale_sessions():
    user = "u-idle"
    session = _attach(user, PAGES)
    async def run():
        from app.services import browser_session as bs
        await session.bind()
        session.last_used = time.monotonic() - 10_000  # well past idle
        closed = await bs.sweep_idle_sessions()
        assert closed == 1
        assert bs.get_session(user) is None
    asyncio.run(run())


# --------------------------------------------------------------------------- #
# end-to-end §18 approval flow (fake model through the real graph)            #
# --------------------------------------------------------------------------- #
def _approvals_for(client, headers):
    return client.get("/api/approvals", headers=headers).json()


def test_login_flow_credential_approval_end_to_end(client, fake_router,
                                                   auth_headers):
    headers = auth_headers()
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_open", "args": {"url": LOGIN_URL},
            "id": "call_open1", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_fill",
            "args": {"selector": "#user", "text": "@credential:username"},
            "id": "call_fill1", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(content="Logged you in securely."))

    first = client.post("/api/chat", json={
        "message": "log into my bank account",
    }, headers=headers)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "paused_approval"
    approval = body["approval"]
    assert approval is not None
    assert approval["tool_name"] == "browser_fill"
    assert approval["kind"] == "tool"
    assert approval["credential"]["domain"] == "bank.example.com"
    assert approval["field"] == "username"
    assert "hunter2" not in json.dumps(body)

    # approve the fill WITHOUT credentials -> the fill re-runs, finds nothing
    # stored and pauses for a dedicated credential entry (§18)
    resumed = client.post(f"/api/approvals/{approval['id']}/approve",
                          headers=headers)
    assert resumed.status_code == 200, resumed.text
    res = resumed.json()
    assert res["status"] == "paused_approval"
    assert res["approval"]["kind"] == "credentials"
    assert res["approval"]["field"] == "username"
    assert res["approval"]["workflow_state"] == "missing_information"
    assert res["approval"]["requires_user_approval"] is True
    assert "hunter2" not in json.dumps(res)

    # approve WITH the credentials -> stored encrypted, fill injects them
    final = client.post(
        f"/api/approvals/{res['approval']['id']}/approve",
        headers=headers,
        json={"credentials": {"username": "bankuser", "secret": "hunter2"}},
    )
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "completed"
    assert final.json()["reply"] == "Logged you in securely."
    assert "hunter2" not in json.dumps(final.json())
    assert "hunter2" not in json.dumps(_approvals_for(client, headers))
    activity = client.get("/api/activity", headers=headers).json()
    assert "hunter2" not in json.dumps(activity)

    with SessionLocal() as db:
        uid = db.scalar(
            select(User.id).where(User.email == "user@test.com"))
        row = credential_store.get_credential(
            db, user_id=uid, domain="bank.example.com")
        assert row is not None
        assert row.username == "bankuser"
        username, secret = credential_store.decrypt_row(row)
        assert username == "bankuser"
        assert secret == "hunter2"
        rows = db.scalars(
            select(Credential).where(Credential.user_id == uid)).all()
        assert all("hunter2" not in (r.secret or "") for r in rows)


def test_login_flow_credentials_supplied_on_first_approval(client, fake_router,
                                                           auth_headers):
    """The smoother UX: the fill approval already carries a credential
    sub-form; submitting credentials there stores them and the resume injects
    them in one go."""
    headers = auth_headers()
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_open", "args": {"url": LOGIN_URL},
            "id": "call_open2", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_fill",
            "args": {"selector": "#pass", "text": "@credential:password"},
            "id": "call_fill2", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(content="You are signed in."))

    first = client.post("/api/chat", json={
        "message": "sign me into my bank",
    }, headers=headers)
    assert first.status_code == 200
    approval = first.json()["approval"]
    assert approval["kind"] == "tool"
    assert approval["credential"]["domain"] == "bank.example.com"

    final = client.post(
        f"/api/approvals/{approval['id']}/approve",
        headers=headers,
        json={"credentials": {"username": "bob", "secret": "p4ssword"}},
    )
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "completed"
    assert "p4ssword" not in json.dumps(final.json())

    with SessionLocal() as db:
        uid = db.scalar(
            select(User.id).where(User.email == "user@test.com"))
        row = credential_store.get_credential(
            db, user_id=uid, domain="bank.example.com")
        assert row is not None
        assert credential_store.decrypt_row(row) == ("bob", "p4ssword")


def test_credentials_approval_cannot_be_approved_without_credentials(
        client, fake_router, auth_headers):
    headers = auth_headers()
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_open", "args": {"url": LOGIN_URL},
            "id": "call_open3", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_fill",
            "args": {"selector": "#user", "text": "@credential:username"},
            "id": "call_fill3", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(content="done."))

    first = client.post("/api/chat", json={"message": "login please"},
                        headers=headers)
    approval = first.json()["approval"]
    resumed = client.post(f"/api/approvals/{approval['id']}/approve",
                          headers=headers)
    assert resumed.status_code == 200
    assert resumed.json()["approval"]["kind"] == "credentials"

    # empty credential body must be rejected (no infinite resume loop) — the
    # pydantic schema rejects blanks before our handler ever runs
    rejected = client.post(
        f"/api/approvals/{resumed.json()['approval']['id']}/approve",
        headers=headers, json={"credentials": {"username": "", "secret": ""}})
    assert rejected.status_code == 422


# --------------------------------------------------------------------------- #
# artifacts endpoint (§16)                                                    #
# --------------------------------------------------------------------------- #
def test_artifact_endpoint_owner_only_and_traversal_safe(client, auth_headers):
    from sqlalchemy import select

    from app.config import get_settings

    from app.database.session import SessionLocal
    from app.models.user import User

    headers = auth_headers("owner@test.com")
    other = auth_headers("other@test.com")
    with SessionLocal() as db:
        owner_id = db.scalar(
            select(User.id).where(User.email == "owner@test.com"))
    user_folder = get_settings().upload_dir / owner_id
    user_folder.mkdir(parents=True, exist_ok=True)
    (user_folder / "shot.png").write_bytes(b"\x89PNG fake")

    png_url = f"/api/artifacts/{owner_id}/shot.png"
    ok = client.get(png_url, headers=headers)
    assert ok.status_code == 200, ok.text
    owner_token = headers["Authorization"].removeprefix("Bearer ")
    assert client.get(f"{png_url}?token={owner_token}").status_code == 200
    assert client.get(png_url).status_code == 401

    # a different user cannot read someone else's artifact
    assert client.get(png_url, headers=other).status_code == 403
    assert client.get(
        f"{png_url}?token={other['Authorization'].removeprefix('Bearer ')}"
    ).status_code == 403
    # traversal out of the upload root is refused
    traversal = client.get(
        f"/api/artifacts/{owner_id}/../other.png", headers=headers
    )
    assert traversal.status_code in {403, 404}
    assert client.get(f"/api/artifacts/{owner_id}/missing.png",
                      headers=headers).status_code == 404


# --------------------------------------------------------------------------- #
# screenshots collected from a run (§16)                                       #
# --------------------------------------------------------------------------- #
def test_run_collects_artifacts_in_response(client, fake_router, auth_headers):
    headers = auth_headers()
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_open", "args": {"url": LOGIN_URL},
            "id": "call_open4", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_screenshot", "args": {},
            "id": "call_shot1", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(content="Here is a screenshot."))

    resp = client.post("/api/chat", json={
        "message": "show me the accounts page",
    }, headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "completed"
    assert len(body["artifacts"]) == 1
    artifact = body["artifacts"][0]
    assert artifact["kind"] == "screenshot"
    assert artifact["mime"] == "image/png"
    # and the file is actually retrievable though the authenticated endpoint
    from app.config import get_settings

    path = get_settings().upload_dir / body["artifacts"][0]["url"].split(
        "/api/artifacts/", 1)[1]
    assert path.exists()
    fetched = client.get(artifact["url"], headers=headers)
    assert fetched.status_code == 200
    assert fetched.headers["content-type"].startswith("image/png")


def test_browser_status_emits_through_stream(client, fake_router, auth_headers):
    headers = auth_headers()
    fake_router.script.append(AIMessage(
        content="", tool_calls=[{
            "name": "browser_open", "args": {"url": "https://example.com/"},
            "id": "call_open5", "type": "tool_call",
        }],
    ))
    fake_router.script.append(AIMessage(content="Done."))

    with client.stream("POST", "/api/chat", json={
        "message": "navigate to https://example.com/ in the browser",
        "stream": True,
    }, headers=headers) as resp:
        assert resp.status_code == 200
        events = []
        event_type = None
        for line in resp.iter_lines():
            if line.startswith("event: "):
                event_type = line.split(":", 1)[1].strip()
            elif line.startswith("data: "):
                events.append((event_type, line.split(":", 1)[1].strip()))
    types = {name for name, _ in events}
    assert "browser_status" in types
    payload = next(json.loads(d) for t, d in events if t == "browser_status")
    assert payload["browser"]["url"] == "https://example.com/"
    assert payload["browser"]["session_open"] is True
    assert json.dumps(events).count("browser_status") >= 1
    assert "intent" in types


def test_direct_browser_status_open_navigate_and_close_api(client, auth_headers):
    headers = auth_headers("browser-api@test.com")
    status = client.get("/api/browser/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["browser"]["session_open"] is False

    opened = client.post(
        "/api/browser/open",
        headers=headers,
        json={"url": "https://example.com/"},
    )
    assert opened.status_code == 200
    assert opened.json()["browser"]["url"] == "https://example.com/"
    assert opened.json()["browser"]["session_open"] is True

    navigated = client.post(
        "/api/browser/navigate",
        headers=headers,
        json={"url": "https://example.com/about"},
    )
    assert navigated.status_code == 200
    assert navigated.json()["browser"]["url"] == "https://example.com/about"
    assert navigated.json()["browser"]["can_back"] is True

    inspected = client.get("/api/browser/inspect", headers=headers)
    assert inspected.status_code == 200
    assert "text" in inspected.json()
    assert isinstance(inspected.json()["links"], list)
    assert isinstance(inspected.json()["inputs"], list)
    assert isinstance(inspected.json()["tables"], list)

    scrolled = client.post(
        "/api/browser/scroll",
        headers=headers,
        json={"direction": "down", "amount": 600},
    )
    assert scrolled.status_code == 200

    backed = client.post("/api/browser/back", headers=headers)
    assert backed.status_code == 200
    assert backed.json()["browser"]["url"] == "https://example.com/"

    forwarded = client.post("/api/browser/forward", headers=headers)
    assert forwarded.status_code == 200
    assert forwarded.json()["browser"]["url"] == "https://example.com/about"

    closed = client.post("/api/browser/close", headers=headers)
    assert closed.status_code == 200
    assert closed.json()["browser"]["session_open"] is False


def test_direct_browser_api_rejects_private_urls(client, auth_headers):
    headers = auth_headers("browser-api-private@test.com")
    response = client.post(
        "/api/browser/open",
        headers=headers,
        json={"url": "http://127.0.0.1:8000/admin"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BROWSER_URL_BLOCKED"


def test_private_page_via_env_override_blocked_download():
    """browser_download URLs are validated like every other browser URL."""
    user = "u-dl-guard"
    _attach(user, PAGES)
    out, _ = _run_flow(user, [
        ("browser_open", {"url": LOGIN_URL}),
        ("browser_download", {"url": "ftp://files.example.com/x"}),
    ])
    assert out[1]["error"]["code"] == "BLOCKED_SCHEME"
    assert out[0]["success"] is True