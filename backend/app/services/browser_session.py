"""Persistent per-user browser session manager (spec §16, §17, §18, §19).

* One isolated session per user with a navigation history stack
  (back/forward) and an idle timeout safety net.
* Lifecycle is tied to a run/task: sessions are closed when the owning run
  finalizes, when ``browser_close`` is called, or after an idle period.
* Playwright instances must live in the event loop that created them — the
  manager detects loop migration and re-creates the session (tests run each
  ``asyncio.run`` in a fresh loop).

The driver (real Playwright or the offline fake) is injected by
:func:`open_session`, so the state machine itself is fully testable offline.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field

from app.config import get_settings
from app.database.session import SessionLocal
from app.models.browser import BrowserSessionState
from app.services import credential_store
from app.services.browser_driver import BrowserDriver, DriverError, create_driver
logger = logging.getLogger("jalora.browser")


class NoSession(RuntimeError):
    """No usable session/open history for this operation."""


@dataclass
class BrowserStatus:
    url: str = ""
    title: str = ""
    can_back: bool = False
    can_forward: bool = False
    session_open: bool = False
    persist_across_tasks: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "url": self.url,
            "title": self.title,
            "can_back": self.can_back,
            "can_forward": self.can_forward,
            "session_open": self.session_open,
            "persist_across_tasks": self.persist_across_tasks,
        }


@dataclass
class BrowserSession:
    user_id: str
    driver: BrowserDriver
    history: list[str] = field(default_factory=list)
    index: int = -1
    loop: asyncio.AbstractEventLoop | None = None
    last_used: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock | None = None
    _open: bool = False
    persist_across_tasks: bool = False
    encrypted_storage_state: str | None = None

    @property
    def is_open(self) -> bool:
        return self._open

    def _touch(self) -> None:
        self.last_used = time.monotonic()

    def idle_seconds(self) -> float:
        return time.monotonic() - self.last_used

    async def bind(self) -> None:
        """Attach to the current loop: recreate if it migrated or was closed."""
        loop = asyncio.get_running_loop()
        if self._open and self.loop is not loop:
            await self.close_resource()
        if not self._open:
            if self.encrypted_storage_state:
                try:
                    saved_session = json.loads(
                        credential_store.fernet_decrypt(self.encrypted_storage_state)
                    )
                except credential_store.CredentialStoreError as exc:
                    raise DriverError(exc.code, exc.detail) from exc
                except (TypeError, ValueError) as exc:
                    raise DriverError(
                        "BROWSER_STATE_INVALID",
                        "The saved browser session state is invalid.",
                    ) from exc
                if (
                    not isinstance(saved_session, dict)
                    or not isinstance(saved_session.get("storage_state"), dict)
                    or not isinstance(saved_session.get("history", []), list)
                    or not all(
                        isinstance(url, str)
                        for url in saved_session.get("history", [])
                    )
                ):
                    raise DriverError(
                        "BROWSER_STATE_INVALID",
                        "The saved browser session state is invalid.",
                    )
                storage_state = saved_session["storage_state"]
                self.history = saved_session.get("history", [])
                saved_index = saved_session.get("history_index", -1)
                self.index = (
                    saved_index
                    if isinstance(saved_index, int)
                    and not isinstance(saved_index, bool)
                    and 0 <= saved_index < len(self.history)
                    else len(self.history) - 1
                )
                start_with_state = getattr(self.driver, "start_with_storage_state", None)
                if callable(start_with_state):
                    await start_with_state(storage_state)
                else:
                    await self.driver.start()
            else:
                await self.driver.start()
            self._open = True
            self.loop = loop
            if self.index >= 0:
                try:
                    await self._goto(self.history[self.index])
                except Exception:
                    await self.close_resource()
                    raise
        if self.lock is None:
            self.lock = asyncio.Lock()
        self._touch()

    async def _goto(self, url: str) -> None:
        await self.driver.goto(
            url, timeout_ms=int(get_settings().browser_timeout_seconds * 1000)
        )

    async def navigate(self, url: str) -> BrowserStatus:
        """Push `url` onto the history stack (truncating any forward pages)."""
        await self.bind()
        async with self.lock:
            if self.index < len(self.history) - 1:
                self.history = self.history[: self.index + 1]
            await self._goto(url)
            self.history.append(url)
            self.index = len(self.history) - 1
            await self.persist()
            self._touch()
        return await self.snapshot()

    async def back(self) -> BrowserStatus:
        await self.bind()
        if self.index <= 0 or not self.history:
            raise NoSession("No previous page to go back to.")
        async with self.lock:
            self.index -= 1
            await self._goto(self.history[self.index])
            await self.persist()
            self._touch()
        return await self.snapshot()

    async def forward(self) -> BrowserStatus:
        await self.bind()
        if self.index >= len(self.history) - 1:
            raise NoSession("No page to go forward to.")
        async with self.lock:
            self.index += 1
            await self._goto(self.history[self.index])
            await self.persist()
            self._touch()
        return await self.snapshot()

    async def snapshot(self) -> BrowserStatus:
        url = self.history[self.index] if self.index >= 0 else ""
        title = ""
        try:
            current_url = await self.driver.url()
            if current_url:
                url = current_url
        except Exception:  # noqa: BLE001 - snapshot remains best-effort
            pass
        try:
            title = await self.driver.title()
        except Exception:  # noqa: BLE001 - snapshot never raises
            pass
        return BrowserStatus(
            url=url, title=title or "",
            can_back=self.index > 0,
            can_forward=self.index < len(self.history) - 1,
            session_open=self._open,
            persist_across_tasks=self.persist_across_tasks,
        )

    async def close_resource(self) -> None:
        try:
            await self.driver.close()
        except Exception:  # noqa: BLE001 - best effort
            pass
        self._open = False
        self.history = []
        self.index = -1

    async def persist(self) -> None:
        """Encrypt the current Playwright storage state before writing it."""
        if not self.persist_across_tasks or not self._open:
            return
        storage_state_method = getattr(self.driver, "storage_state", None)
        if not callable(storage_state_method):
            raise RuntimeError("The browser driver cannot export storage state.")
        state = await storage_state_method()
        if not isinstance(state, dict):
            raise DriverError(
                "BROWSER_STATE_INVALID",
                "The browser driver returned invalid session state.",
            )
        payload = {
            "storage_state": state,
            "history": self.history,
            "history_index": self.index,
        }
        try:
            encrypted = credential_store.fernet_encrypt(
                json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            )
        except credential_store.CredentialStoreError as exc:
            raise DriverError(exc.code, exc.detail) from exc
        with SessionLocal() as db:
            row = db.get(BrowserSessionState, self.user_id)
            if row is None:
                row = BrowserSessionState(user_id=self.user_id, enabled=True)
                db.add(row)
            row.enabled = True
            row.encrypted_state = encrypted
            db.commit()
        self.encrypted_storage_state = encrypted


def _saved_session(user_id: str) -> BrowserSessionState | None:
    with SessionLocal() as db:
        return db.get(BrowserSessionState, user_id)


def persistence_enabled(user_id: str) -> bool:
    row = _saved_session(user_id)
    return bool(row and row.enabled)


def set_persistence_enabled(user_id: str, enabled: bool) -> None:
    session = _sessions.get(user_id)
    with SessionLocal() as db:
        row = db.get(BrowserSessionState, user_id)
        if not enabled:
            if row is not None:
                db.delete(row)
                db.commit()
            if session is not None:
                session.persist_across_tasks = False
                session.encrypted_storage_state = None
            return
        if row is None:
            row = BrowserSessionState(user_id=user_id, enabled=True)
            db.add(row)
        row.enabled = True
        db.commit()
    if session is not None:
        session.persist_across_tasks = True


async def clear_saved_session(user_id: str) -> None:
    with SessionLocal() as db:
        row = db.get(BrowserSessionState, user_id)
        if row is not None:
            row.encrypted_state = None
            db.commit()
    session = _sessions.get(user_id)
    if session is not None:
        session.encrypted_storage_state = None
        session.history = []
        session.index = -1


_sessions: dict[str, BrowserSession] = {}


def get_session(user_id: str) -> BrowserSession | None:
    return _sessions.get(user_id)


def attach_session(session: BrowserSession) -> None:
    """Register an externally created session (tests inject a fake driver)."""
    _sessions[session.user_id] = session


def detach_session(user_id: str) -> None:
    _sessions.pop(user_id, None)


async def open_session(user_id: str) -> BrowserSession:
    """Return the user's session, creating it with the resolved driver.
    A stale session (loop mismatch) is closed and re-bound to the current
    loop; an attached-but-not-started session (tests inject a seeded fake
    driver) is started rather than discarded."""
    existing = _sessions.get(user_id)
    loop = asyncio.get_running_loop()
    if existing is not None and existing.is_open and existing.loop is loop:
        await existing.bind()
        return existing
    if existing is not None and existing.is_open and existing.loop is not loop:
        await existing.close_resource()
    if existing is not None and not existing.is_open:
        await existing.bind()
        _sessions[user_id] = existing
        return existing
    saved = _saved_session(user_id)
    session = BrowserSession(
        user_id=user_id,
        driver=create_driver(),
        persist_across_tasks=bool(saved and saved.enabled),
        encrypted_storage_state=(
            saved.encrypted_state if saved and saved.enabled else None
        ),
    )
    await session.bind()
    _sessions[user_id] = session
    return session


async def close_user_session(
    user_id: str, *, preserve_state: bool = False
) -> None:
    session = _sessions.pop(user_id, None)
    try:
        if preserve_state and session is not None:
            await session.persist()
        elif not preserve_state and (
            (session is not None and session.persist_across_tasks)
            or persistence_enabled(user_id)
        ):
            await clear_saved_session(user_id)
    finally:
        if session is not None:
            await session.close_resource()


async def close_all_sessions() -> None:
    for user_id in list(_sessions.keys()):
        await close_user_session(user_id, preserve_state=True)


async def sweep_idle_sessions() -> int:
    """Close sessions idle past the timeout (safety net, spec §16 lifecycle)."""
    idle = get_settings().browser_session_idle_seconds
    now = time.monotonic()
    stale = [u for u, s in _sessions.items() if now - s.last_used > idle]
    for user_id in stale:
        await close_user_session(user_id, preserve_state=True)
    return len(stale)