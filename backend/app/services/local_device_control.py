from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from app.errors import BadRequestError, ConflictError, ServiceUnavailableError


@dataclass(frozen=True)
class _WindowTarget:
    hwnd: int
    process_id: int
    title: str | None = None
    executable_path: str | None = None


_launched_processes: dict[tuple[str, str], subprocess.Popen] = {}
_launched_windows: dict[tuple[str, str], _WindowTarget] = {}
_launch_window_baselines: dict[tuple[str, str], set[int]] = {}
_shell_launch_targets: dict[tuple[str, str], str] = {}
_process_lock = RLock()
_WM_CLOSE = 0x0010
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_WHEEL = 0x0800
_WHEEL_DELTA = 120
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004
_KEYS = {
    "ENTER": 0x0D,
    "TAB": 0x09,
    "ESC": 0x1B,
    "BACKSPACE": 0x08,
    "SPACE": 0x20,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
}
_START_MENU_RESULT_PREFIX = "PP\ue000"
_START_MENU_RESULT_SEPARATOR = "\ue001"


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HardwareInput(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [
        ("mi", _MouseInput),
        ("ki", _KeyboardInput),
        ("hi", _HardwareInput),
    ]


class _Input(ctypes.Structure):
    _anonymous_ = ("union",)
    _fields_ = [("type", wintypes.DWORD), ("union", _InputUnion)]


def validate_executable_path(value: str) -> str:
    if sys.platform != "win32":
        raise ServiceUnavailableError(
            "Local app control currently supports Windows only.",
            "LOCAL_APP_CONTROL_UNSUPPORTED",
        )
    path = Path(value).expanduser()
    if not path.is_absolute() or path.suffix.casefold() != ".exe":
        raise BadRequestError(
            "Choose an absolute path to a Windows .exe file.",
            "INVALID_APP_PATH",
        )
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise BadRequestError(
            "The selected executable could not be found.",
            "APP_NOT_FOUND",
        ) from exc
    if not resolved.is_file():
        raise BadRequestError("The selected path is not a file.", "INVALID_APP_PATH")
    return str(resolved)


def is_running(user_id: str, app_id: str) -> bool:
    with _process_lock:
        key = (user_id, app_id)
        target = _launched_windows.get(key)
        if target is not None:
            if _window_target_is_open(target):
                return True
            _launched_windows.pop(key, None)
        if key in _shell_launch_targets:
            return False
        process = _launched_processes.get(key)
        if process is not None and process.poll() is None:
            return True
        if process is not None:
            target = _find_launched_window(process.pid, _launch_window_baselines.get(key, set()))
            if target is not None:
                _launched_windows[key] = target
                return True
        return False


def launch_local_app(
    user_id: str,
    app_id: str,
    executable_path: str,
    *,
    launch_target: str | None = None,
) -> dict[str, int | str]:
    executable_path = validate_executable_path(executable_path)
    key = (user_id, app_id)
    with _process_lock:
        process = _launched_processes.get(key)
        target = _launched_windows.get(key)
        if target is not None and _window_target_is_open(target):
            _focus_app_window(target.process_id, target.hwnd)
            return {
                "status": "already_running",
                "process_id": target.process_id,
                "window_process_id": target.process_id,
                "window_handle": target.hwnd,
            }
        if process is not None and process.poll() is None:
            raise ConflictError("Jalora already launched this app and it is running.")
        _launched_windows.pop(key, None)
        _launch_window_baselines.pop(key, None)
        _shell_launch_targets.pop(key, None)
        if launch_target == "recycle_bin":
            return _launch_recycle_bin(user_id, app_id, executable_path)
        if launch_target is not None:
            raise BadRequestError("Unsupported local app launch target.", "INVALID_APP_TARGET")
        baseline = (
            {hwnd for hwnd, _process_id, _title in _top_level_windows()}
            if os.name == "nt"
            else set()
        )
        try:
            process = subprocess.Popen(
                [executable_path],
                shell=False,
                close_fds=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise ServiceUnavailableError(
                f"Windows could not start the approved app: {exc}",
                "APP_LAUNCH_FAILED",
            ) from exc
        _launched_processes[key] = process
        _launch_window_baselines[key] = baseline
        if process.poll() is not None:
            target = _find_launched_window(process.pid, baseline)
            if target is not None:
                _launched_windows[key] = target
        return {"status": "started", "process_id": process.pid}


def _normalized_app_name(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


def _matching_start_menu_app_results(search_window, app_name: str) -> list:
    requested_name = _normalized_app_name(app_name)
    exact_matches = []
    alias_matches = []
    for control in search_window.descendants()[:300]:
        info = control.element_info
        automation_id = str(info.automation_id or "")
        if (
            info.control_type != "ListItem"
            or not automation_id.startswith(_START_MENU_RESULT_PREFIX)
        ):
            continue
        result_name = automation_id[
            len(_START_MENU_RESULT_PREFIX):
        ].split(_START_MENU_RESULT_SEPARATOR, 1)[0].strip()
        normalized_result = _normalized_app_name(result_name)
        if normalized_result == requested_name:
            exact_matches.append((result_name, control))
        elif (
            normalized_result.endswith(f" {requested_name}")
            or normalized_result.startswith(f"{requested_name} ")
        ):
            alias_matches.append((result_name, control))
    return exact_matches or alias_matches


def _foreground_window_details() -> tuple[int, int, str] | None:
    if os.name != "nt":
        return None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_foreground = user32.GetForegroundWindow
    get_foreground.restype = wintypes.HWND
    hwnd = get_foreground()
    is_visible = user32.IsWindowVisible
    is_visible.argtypes = [wintypes.HWND]
    is_visible.restype = wintypes.BOOL
    if not hwnd or not is_visible(hwnd):
        return None
    process_id = wintypes.DWORD()
    get_process_id = user32.GetWindowThreadProcessId
    get_process_id.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    get_process_id.restype = wintypes.DWORD
    if not get_process_id(hwnd, ctypes.byref(process_id)):
        return None
    get_text_length = user32.GetWindowTextLengthW
    get_text_length.argtypes = [wintypes.HWND]
    get_text_length.restype = ctypes.c_int
    title_length = get_text_length(hwnd)
    title_buffer = ctypes.create_unicode_buffer(max(title_length, 0) + 1)
    get_text = user32.GetWindowTextW
    get_text.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    get_text.restype = ctypes.c_int
    get_text(hwnd, title_buffer, len(title_buffer))
    return int(hwnd), int(process_id.value), title_buffer.value


def _wait_for_selected_app_window(
    *,
    search_hwnd: int,
    previous_hwnd: int | None,
    app_name: str,
) -> _WindowTarget:
    deadline = time.monotonic() + 10
    observed_hwnd = None
    stable_since = 0.0
    while time.monotonic() < deadline:
        details = _foreground_window_details()
        if details is not None:
            hwnd, process_id, title = details
            is_previous_app = (
                hwnd == previous_hwnd
                and _normalized_app_name(app_name) in _normalized_app_name(title)
            )
            is_candidate = (
                hwnd != search_hwnd
                and title.strip().casefold() not in {"", "program manager", "taskbar"}
                and (hwnd != previous_hwnd or is_previous_app)
            )
            if is_candidate:
                if hwnd != observed_hwnd:
                    observed_hwnd = hwnd
                    stable_since = time.monotonic()
                elif time.monotonic() - stable_since >= 0.25:
                    return _WindowTarget(hwnd=hwnd, process_id=process_id)
            else:
                observed_hwnd = None
        time.sleep(0.1)
    raise ServiceUnavailableError(
        f"Windows did not bring the selected app '{app_name}' to the foreground.",
        "APP_WINDOW_NOT_FOUND",
    )


def launch_app_from_start_menu(
    user_id: str,
    app_id: str,
    app_name: str,
) -> dict[str, int | str]:
    if os.name != "nt":
        raise ServiceUnavailableError(
            "Screen-based app launching is available only on Windows.",
            "LOCAL_APP_CONTROL_UNSUPPORTED",
        )
    if not app_name.strip() or len(app_name) > 120 or any(
        ord(character) < 32 or ord(character) == 127 for character in app_name
    ):
        raise BadRequestError(
            "Enter an app name between 1 and 120 printable characters.",
            "INVALID_APP_NAME",
        )

    key = (user_id, app_id)
    with _process_lock:
        target = _launched_windows.get(key)
        if target is not None and _window_target_is_open(target):
            _focus_app_window(target.process_id, target.hwnd)
            return {
                "status": "already_running",
                "process_id": target.process_id,
                "window_process_id": target.process_id,
                "window_handle": target.hwnd,
            }
        _launched_windows.pop(key, None)

        try:
            from pywinauto import Desktop, keyboard
            from pywinauto.findwindows import ElementNotFoundError
            from pywinauto.timings import TimeoutError as UIAutomationTimeoutError
        except ImportError as exc:
            raise ServiceUnavailableError(
                "Screen-based app launching requires pywinauto.",
                "ACCESSIBILITY_DEPENDENCY_MISSING",
            ) from exc

        previous = _foreground_window_details()
        previous_hwnd = previous[0] if previous is not None else None
        active_search_window = None
        try:
            desktop = Desktop(backend="uia")

            def current_search_window():
                for title in ("Start", "Search"):
                    spec = desktop.window(
                        title=title,
                        class_name="Windows.UI.Core.CoreWindow",
                    )
                    if not spec.exists(timeout=0.1):
                        continue
                    try:
                        return spec.wrapper_object()
                    except (ElementNotFoundError, UIAutomationTimeoutError):
                        continue
                return None

            start_window = current_search_window()
            if start_window is None:
                taskbar_spec = desktop.window(class_name="Shell_TrayWnd")
                if taskbar_spec.exists(timeout=0.1):
                    try:
                        taskbar = taskbar_spec.wrapper_object()
                        start_buttons = [
                            control
                            for control in taskbar.descendants()[:100]
                            if control.element_info.automation_id == "StartButton"
                            and control.element_info.control_type == "Button"
                        ]
                        if len(start_buttons) == 1:
                            start_buttons[0].click_input()
                    except (ElementNotFoundError, UIAutomationTimeoutError):
                        pass

            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and start_window is None:
                start_window = current_search_window()
                time.sleep(0.1)
            if start_window is None:
                keyboard.send_keys("^{ESC}")
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline and start_window is None:
                    start_window = current_search_window()
                    time.sleep(0.1)
            if start_window is None:
                raise ServiceUnavailableError(
                    "Windows Start search did not open.",
                    "APP_SEARCH_UNAVAILABLE",
                )
            active_search_window = start_window
            search_box = next(
                (
                    control
                    for control in start_window.descendants()[:300]
                    if control.element_info.automation_id == "SearchTextBox"
                    and control.element_info.control_type == "Edit"
                ),
                None,
            )
            if search_box is None:
                raise ServiceUnavailableError(
                    "Windows Start search does not expose an accessible search box.",
                    "APP_SEARCH_UNAVAILABLE",
                )
            search_box.set_edit_text(app_name.strip())

            matches = []
            search_window = None
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                candidate_window = current_search_window()
                if candidate_window is not None:
                    try:
                        matches = _matching_start_menu_app_results(
                            candidate_window,
                            app_name,
                        )
                    except (ElementNotFoundError, UIAutomationTimeoutError):
                        continue
                    if matches:
                        search_window = candidate_window
                        active_search_window = candidate_window
                        break
                if matches:
                    break
                time.sleep(0.15)
            if not matches or search_window is None:
                raise BadRequestError(
                    f"Windows Start search did not find an installed app named "
                    f"'{app_name.strip()}'. No app was launched.",
                    "APP_SEARCH_RESULT_NOT_FOUND",
                )
            if len(matches) > 1:
                names = ", ".join(sorted({match[0] for match in matches}))
                raise ConflictError(
                    f"Windows Start search found multiple matching apps: {names}. "
                    "Use a more specific app name."
                )

            search_hwnd = int(search_window.handle)
            matches[0][1].click_input()
            active_search_window = None
            target = _wait_for_selected_app_window(
                search_hwnd=search_hwnd,
                previous_hwnd=previous_hwnd,
                app_name=matches[0][0],
            )
        except (BadRequestError, ConflictError, ServiceUnavailableError):
            if active_search_window is not None:
                active_search_window.set_focus()
                keyboard.send_keys("{ESC}")
            raise
        except Exception as exc:
            if active_search_window is not None:
                active_search_window.set_focus()
                keyboard.send_keys("{ESC}")
            raise ServiceUnavailableError(
                "Windows could not search for or open the selected app through "
                "the Start menu.",
                "APP_SEARCH_FAILED",
            ) from exc

        _launched_windows[key] = target
        return {
            "status": "started",
            "process_id": target.process_id,
            "window_process_id": target.process_id,
            "window_handle": target.hwnd,
        }


def _window_enum_callback_type():
    callback_factory = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)
    return callback_factory(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _request_window_close(
    process_id: int, target_hwnd: int | None = None
) -> int:
    if os.name != "nt":
        raise ServiceUnavailableError(
            "Graceful app closing is available only on Windows.",
            "LOCAL_APP_CONTROL_UNSUPPORTED",
        )
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    close_windows = 0

    callback_type = _window_enum_callback_type()

    @callback_type
    def visit_window(hwnd: int, parameter: int) -> bool:
        nonlocal close_windows
        del parameter
        if (
            (target_hwnd is not None and int(hwnd) != target_hwnd)
            or process_id not in _window_process_ids(user32, int(hwnd))
            or not is_visible(hwnd)
        ):
            return True
        if post_message(hwnd, _WM_CLOSE, 0, 0):
            close_windows += 1
        return True

    enum_windows = user32.EnumWindows
    enum_windows.argtypes = [callback_type, wintypes.LPARAM]
    enum_windows.restype = wintypes.BOOL
    post_message = user32.PostMessageW
    post_message.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    post_message.restype = wintypes.BOOL
    is_visible = user32.IsWindowVisible
    is_visible.argtypes = [wintypes.HWND]
    is_visible.restype = wintypes.BOOL
    target_hwnd = int(target_hwnd) if target_hwnd is not None else None

    if not enum_windows(visit_window, 0):
        error = ctypes.get_last_error()
        raise OSError(error or 1, "Could not enumerate application windows.")
    return close_windows


def _top_level_windows() -> list[tuple[int, int, str]]:
    if os.name != "nt":
        raise ServiceUnavailableError(
            "Desktop window discovery is available only on Windows.",
            "LOCAL_APP_CONTROL_UNSUPPORTED",
        )
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    windows: list[tuple[int, int, str]] = []
    callback_type = _window_enum_callback_type()

    is_visible = user32.IsWindowVisible
    is_visible.argtypes = [wintypes.HWND]
    is_visible.restype = wintypes.BOOL
    get_process_id = user32.GetWindowThreadProcessId
    get_process_id.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    get_process_id.restype = wintypes.DWORD
    get_text_length = user32.GetWindowTextLengthW
    get_text_length.argtypes = [wintypes.HWND]
    get_text_length.restype = ctypes.c_int
    get_text = user32.GetWindowTextW
    get_text.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    get_text.restype = ctypes.c_int

    @callback_type
    def collect_window(hwnd: int, parameter: int) -> bool:
        del parameter
        if not is_visible(hwnd):
            return True
        process_id = wintypes.DWORD()
        if not get_process_id(hwnd, ctypes.byref(process_id)):
            return True
        length = get_text_length(hwnd)
        title_buffer = ctypes.create_unicode_buffer(max(length, 0) + 1)
        get_text(hwnd, title_buffer, len(title_buffer))
        windows.append((int(hwnd), int(process_id.value), title_buffer.value))
        return True

    enum_windows = user32.EnumWindows
    enum_windows.argtypes = [callback_type, wintypes.LPARAM]
    enum_windows.restype = wintypes.BOOL
    if not enum_windows(collect_window, 0):
        error = ctypes.get_last_error()
        raise OSError(error or 1, "Could not enumerate visible application windows.")
    return windows


def _window_process_ids(user32, hwnd: int) -> set[int]:
    callback_type = _window_enum_callback_type()
    get_process_id = user32.GetWindowThreadProcessId
    get_process_id.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    get_process_id.restype = wintypes.DWORD
    process_ids: set[int] = set()
    root_process_id = wintypes.DWORD()
    if not get_process_id(hwnd, ctypes.byref(root_process_id)):
        raise OSError(ctypes.get_last_error(), "Could not verify the app window owner.")
    process_ids.add(int(root_process_id.value))
    callback_errors: list[int] = []

    @callback_type
    def collect_child_process_id(child_hwnd: int, _parameter: int) -> bool:
        child_process_id = wintypes.DWORD()
        if not get_process_id(child_hwnd, ctypes.byref(child_process_id)):
            callback_errors.append(ctypes.get_last_error())
            return False
        process_ids.add(int(child_process_id.value))
        return True

    enum_child_windows = user32.EnumChildWindows
    enum_child_windows.argtypes = [wintypes.HWND, callback_type, wintypes.LPARAM]
    enum_child_windows.restype = wintypes.BOOL
    if not enum_child_windows(hwnd, collect_child_process_id, 0):
        error = callback_errors[0] if callback_errors else ctypes.get_last_error()
        raise OSError(error, "Could not verify the app window descendants.")
    if callback_errors:
        raise OSError(callback_errors[0], "Could not verify the app window descendants.")
    return process_ids


def _find_launched_window(process_id: int, baseline: set[int]) -> _WindowTarget | None:
    if os.name != "nt":
        return None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    matches = [
        _WindowTarget(hwnd=hwnd, process_id=process_id)
        for hwnd, _window_owner_id, _title in _top_level_windows()
        if hwnd not in baseline and process_id in _window_process_ids(user32, hwnd)
    ]
    if len(matches) > 1:
        raise ConflictError(
            "More than one new window belongs to the selected app. "
            "Close extra windows and launch it again."
        )
    return matches[0] if matches else None


def _same_windows_path(left: str, right: str) -> bool:
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(
        os.path.realpath(right)
    )


def _recycle_bin_windows(executable_path: str) -> list[_WindowTarget]:
    try:
        import psutil
    except ImportError as exc:
        raise ServiceUnavailableError(
            "Recycle Bin launch verification requires psutil.",
            "WINDOW_VERIFICATION_DEPENDENCY_MISSING",
        ) from exc

    matches = []
    for hwnd, process_id, title in _top_level_windows():
        if title.strip().casefold() not in {
            "recycle bin",
            "recycle bin - file explorer",
        }:
            continue
        try:
            owner_executable = psutil.Process(process_id).exe()
        except (psutil.Error, OSError):
            continue
        if _same_windows_path(owner_executable, executable_path):
            matches.append(
                _WindowTarget(
                    hwnd=hwnd,
                    process_id=process_id,
                    title=title,
                    executable_path=executable_path,
                )
            )
    return matches


def _window_target_is_open(target: _WindowTarget) -> bool:
    if os.name != "nt":
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    is_window = user32.IsWindow
    is_window.argtypes = [wintypes.HWND]
    is_window.restype = wintypes.BOOL
    get_window_text = user32.GetWindowTextW
    get_window_text.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    get_window_text.restype = ctypes.c_int
    get_process_id = user32.GetWindowThreadProcessId
    get_process_id.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    get_process_id.restype = wintypes.DWORD
    if not is_window(target.hwnd):
        return False
    if target.title is not None:
        title_buffer = ctypes.create_unicode_buffer(512)
        get_window_text(target.hwnd, title_buffer, len(title_buffer))
        if title_buffer.value != target.title:
            return False
    if target.process_id not in _window_process_ids(user32, target.hwnd):
        return False
    if target.executable_path is not None:
        try:
            import psutil
        except ImportError as exc:
            raise ServiceUnavailableError(
                "Recycle Bin verification requires psutil.",
                "WINDOW_VERIFICATION_DEPENDENCY_MISSING",
            ) from exc
        try:
            owner_executable = psutil.Process(target.process_id).exe()
        except (psutil.Error, OSError):
            return False
        return _same_windows_path(owner_executable, target.executable_path)
    return True


def _launch_recycle_bin(
    user_id: str, app_id: str, executable_path: str
) -> dict[str, int | str]:
    windows_directory = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if not windows_directory:
        raise ServiceUnavailableError(
            "Windows could not identify its system directory.",
            "RECYCLE_BIN_LAUNCH_UNAVAILABLE",
        )
    explorer_path = str((Path(windows_directory) / "explorer.exe").resolve())
    if not _same_windows_path(executable_path, explorer_path):
        raise BadRequestError(
            "Recycle Bin must be registered with the Windows Explorer executable.",
            "INVALID_APP_TARGET",
        )

    existing_windows = _recycle_bin_windows(explorer_path)
    if existing_windows:
        raise ConflictError(
            "Recycle Bin is already open. Close it and retry so Jalora can verify "
            "the exact window it opens."
        )
    key = (user_id, app_id)
    try:
        process = subprocess.Popen(
            [explorer_path, "shell:RecycleBinFolder"],
            shell=False,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        raise ServiceUnavailableError(
            f"Windows could not open Recycle Bin: {exc}",
            "APP_LAUNCH_FAILED",
        ) from exc

    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        candidates = _recycle_bin_windows(explorer_path)
        if len(candidates) == 1:
            target = candidates[0]
            with _process_lock:
                _launched_processes[key] = process
                _launched_windows[key] = target
                _shell_launch_targets[key] = "recycle_bin"
            return {
                "status": "started",
                "process_id": process.pid,
                "window_process_id": target.process_id,
                "window_handle": target.hwnd,
            }
        if len(candidates) > 1:
            raise ConflictError(
                "Windows opened multiple Recycle Bin windows; Jalora did not choose "
                "which one to control."
            )
        time.sleep(0.1)

    raise ServiceUnavailableError(
        "Windows did not create a verifiable Recycle Bin window.",
        "APP_WINDOW_NOT_FOUND",
    )


def _app_window_target(user_id: str, app_id: str) -> tuple[int, int | None]:
    key = (user_id, app_id)
    with _process_lock:
        target = _launched_windows.get(key)
        if target is not None:
            if _window_target_is_open(target):
                return target.process_id, target.hwnd
            _launched_windows.pop(key, None)
            if key in _shell_launch_targets:
                raise ConflictError("The Jalora-launched Recycle Bin window is no longer open.")

        process = _launched_processes.get(key)
        if process is None:
            raise ConflictError("Open this app through Jalora before operating it.")
        if process.poll() is None:
            return process.pid, None
        if key in _shell_launch_targets:
            raise ConflictError("The Jalora-launched Recycle Bin window is no longer open.")
        target = _find_launched_window(
            process.pid, _launch_window_baselines.get(key, set())
        )
        if target is None:
            raise ConflictError("Open this app through Jalora before operating it.")
        _launched_windows[key] = target
        return target.process_id, target.hwnd


def _foreground_app_window(
    process_id: int, expected_hwnd: int | None = None
):
    if os.name != "nt":
        raise ServiceUnavailableError(
            "Desktop input is available only on Windows.",
            "LOCAL_APP_CONTROL_UNSUPPORTED",
        )
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_foreground = user32.GetForegroundWindow
    get_foreground.restype = wintypes.HWND
    hwnd = get_foreground()
    if not hwnd:
        raise ConflictError("Focus the Jalora-launched app before operating it.")
    if expected_hwnd is not None and int(hwnd) != expected_hwnd:
        raise ConflictError(
            "The foreground window is not the selected Jalora-launched app. "
            "Focus that app and try again."
        )
    if process_id not in _window_process_ids(user32, int(hwnd)):
        raise ConflictError(
            "The foreground window is not the selected Jalora-launched app. "
            "Focus that app and try again."
        )

    class Rect(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    client_rect = Rect()
    get_client_rect = user32.GetClientRect
    get_client_rect.argtypes = [wintypes.HWND, ctypes.POINTER(Rect)]
    get_client_rect.restype = wintypes.BOOL
    if not get_client_rect(hwnd, ctypes.byref(client_rect)):
        raise OSError(ctypes.get_last_error(), "Could not read the app window bounds.")
    return user32, hwnd, client_rect


def _focus_app_window(process_id: int, hwnd: int | None) -> None:
    if hwnd is None:
        return
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    is_window = user32.IsWindow
    is_window.argtypes = [wintypes.HWND]
    is_window.restype = wintypes.BOOL
    if not is_window(hwnd) or process_id not in _window_process_ids(user32, hwnd):
        raise ConflictError("The selected app window is no longer available.")

    get_foreground = user32.GetForegroundWindow
    get_foreground.restype = wintypes.HWND
    if int(get_foreground() or 0) == hwnd:
        return

    get_window_thread_id = user32.GetWindowThreadProcessId
    get_window_thread_id.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    get_window_thread_id.restype = wintypes.DWORD
    attach_thread_input = user32.AttachThreadInput
    attach_thread_input.argtypes = [
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.BOOL,
    ]
    attach_thread_input.restype = wintypes.BOOL
    show_window = user32.ShowWindow
    show_window.argtypes = [wintypes.HWND, ctypes.c_int]
    show_window.restype = wintypes.BOOL
    bring_window_to_top = user32.BringWindowToTop
    bring_window_to_top.argtypes = [wintypes.HWND]
    bring_window_to_top.restype = wintypes.BOOL
    set_foreground = user32.SetForegroundWindow
    set_foreground.argtypes = [wintypes.HWND]
    set_foreground.restype = wintypes.BOOL
    set_active = user32.SetActiveWindow
    set_active.argtypes = [wintypes.HWND]
    set_active.restype = wintypes.HWND
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_current_thread_id = kernel32.GetCurrentThreadId
    get_current_thread_id.restype = wintypes.DWORD

    foreground_hwnd = int(get_foreground() or 0)
    current_thread_id = int(get_current_thread_id())
    thread_ids = {current_thread_id}
    for window_handle in (foreground_hwnd, hwnd):
        if window_handle:
            thread_id = int(get_window_thread_id(window_handle, None))
            if thread_id:
                thread_ids.add(thread_id)

    attached_thread_ids: list[int] = []
    try:
        for thread_id in thread_ids - {current_thread_id}:
            if attach_thread_input(current_thread_id, thread_id, True):
                attached_thread_ids.append(thread_id)
        show_window(hwnd, 9)
        bring_window_to_top(hwnd)
        set_active(hwnd)
        set_foreground(hwnd)
        deadline = time.monotonic() + 1
        while int(get_foreground() or 0) != hwnd and time.monotonic() < deadline:
            time.sleep(0.05)
    finally:
        for thread_id in reversed(attached_thread_ids):
            attach_thread_input(current_thread_id, thread_id, False)

    if int(get_foreground() or 0) != hwnd:
        raise ConflictError(
            "Windows could not focus the selected app. Focus it and try again."
        )


def _window_screen_bounds(user32, hwnd) -> tuple[int, int, int, int]:
    class Rect(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    rect = Rect()
    get_window_rect = user32.GetWindowRect
    get_window_rect.argtypes = [wintypes.HWND, ctypes.POINTER(Rect)]
    get_window_rect.restype = wintypes.BOOL
    if not get_window_rect(hwnd, ctypes.byref(rect)):
        raise ServiceUnavailableError(
            "Windows could not read the selected app's screen bounds.",
            "APP_WINDOW_BOUNDS_UNAVAILABLE",
        )
    return rect.left, rect.top, rect.right, rect.bottom


def _uia_window(process_id: int, hwnd: int):
    try:
        from pywinauto import Desktop

        window = Desktop(backend="uia").window(handle=int(hwnd))
        if not window.exists(timeout=1):
            raise RuntimeError("The selected application window is no longer available.")
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        if process_id not in _window_process_ids(user32, int(hwnd)):
            raise RuntimeError("The selected window no longer belongs to the selected app.")
        return window
    except Exception as exc:
        raise ServiceUnavailableError(
            "Windows UI Automation could not inspect the selected app. "
            "Check that the app is open at the same privilege level as Jalora.",
            "ACCESSIBILITY_INSPECTION_FAILED",
        ) from exc


def inspect_local_app(user_id: str, app_id: str, *, mode: str = "accessibility") -> dict:
    if os.name != "nt":
        raise ServiceUnavailableError(
            "Desktop inspection is available only on Windows.",
            "LOCAL_APP_CONTROL_UNSUPPORTED",
        )
    with _process_lock:
        process_id, expected_hwnd = _app_window_target(user_id, app_id)
        if mode == "accessibility":
            hwnd = expected_hwnd
            if hwnd is None:
                _, hwnd, _ = _foreground_app_window(process_id)
            window = _uia_window(process_id, hwnd)
            controls = []
            try:
                for control in window.descendants()[:300]:
                    info = control.element_info
                    rect = info.rectangle
                    controls.append({
                        "name": str(info.name or "")[:300],
                        "control_type": str(info.control_type or "")[:80],
                        "automation_id": str(info.automation_id or "")[:200],
                        "enabled": bool(info.enabled),
                        "visible": bool(info.visible),
                        "bounds": {
                            "left": int(rect.left),
                            "top": int(rect.top),
                            "right": int(rect.right),
                            "bottom": int(rect.bottom),
                        },
                    })
            except Exception as exc:
                raise ServiceUnavailableError(
                    "Windows returned an incomplete accessibility tree for this app.",
                    "ACCESSIBILITY_INSPECTION_FAILED",
                ) from exc
            return {"mode": mode, "controls": controls, "truncated": len(controls) == 300}

        if mode != "screenshot_ocr":
            raise BadRequestError("Unsupported inspection mode.", "INVALID_INSPECTION_MODE")
        _focus_app_window(process_id, expected_hwnd)
        user32, hwnd, _ = _foreground_app_window(process_id, expected_hwnd)
        try:
            from PIL import ImageGrab
        except ImportError as exc:
            raise ServiceUnavailableError(
                "Screenshot inspection requires Pillow.",
                "SCREENSHOT_DEPENDENCY_MISSING",
            ) from exc
        try:
            screenshot = ImageGrab.grab(
                bbox=_window_screen_bounds(user32, hwnd),
                all_screens=True,
            )
        except Exception as exc:
            raise ServiceUnavailableError(
                "Windows could not capture the selected app window.",
                "SCREENSHOT_CAPTURE_FAILED",
            ) from exc
        try:
            import pytesseract
        except ImportError as exc:
            raise ServiceUnavailableError(
                "OCR requires the pytesseract package and the Tesseract OCR executable.",
                "OCR_DEPENDENCY_MISSING",
            ) from exc
        configured_tesseract = os.environ.get("JALORA_TESSERACT_PATH")
        tesseract = configured_tesseract or shutil.which("tesseract")
        if not tesseract:
            raise ServiceUnavailableError(
                "OCR is not configured. Install Tesseract or set JALORA_TESSERACT_PATH.",
                "OCR_ENGINE_MISSING",
            )
        pytesseract.pytesseract.tesseract_cmd = tesseract
        try:
            text = pytesseract.image_to_string(screenshot, timeout=15)
        except Exception as exc:
            raise ServiceUnavailableError(
                "Tesseract could not read text from the selected app window.",
                "OCR_FAILED",
            ) from exc
        return {"mode": mode, "text": text[:12000], "truncated": len(text) > 12000}


def click_accessible_control(
    user_id: str, app_id: str, *, name: str, automation_id: str | None = None,
) -> dict:
    if os.name != "nt":
        raise ServiceUnavailableError(
            "Desktop input is available only on Windows.",
            "LOCAL_APP_CONTROL_UNSUPPORTED",
        )
    normalized_name = name.strip()
    normalized_id = (automation_id or "").strip()
    if not normalized_name and not normalized_id:
        raise BadRequestError(
            "Specify an accessible control name or automation ID.",
            "ACCESSIBLE_CONTROL_REQUIRED",
        )
    with _process_lock:
        process_id, expected_hwnd = _app_window_target(user_id, app_id)
        _focus_app_window(process_id, expected_hwnd)
        _, hwnd, _ = _foreground_app_window(process_id, expected_hwnd)
        window = _uia_window(process_id, hwnd)
        try:
            matches = []
            seen_runtime_ids = set()
            for control in window.descendants():
                info = control.element_info
                if (
                    (normalized_name and info.name != normalized_name)
                    or (normalized_id and info.automation_id != normalized_id)
                ):
                    continue
                runtime_id = info.runtime_id
                if runtime_id:
                    identity = tuple(runtime_id)
                    if identity in seen_runtime_ids:
                        continue
                    seen_runtime_ids.add(identity)
                matches.append(control)
            if len(matches) != 1:
                raise BadRequestError(
                    "The accessible control must match exactly one item. "
                    f"Jalora found {len(matches)} matches.",
                    "ACCESSIBLE_CONTROL_NOT_UNIQUE",
                )
            control = matches[0]
            if not control.is_enabled() or not control.is_visible():
                raise ConflictError("The selected accessible control is not available.")
            before = [
                (item.element_info.control_type, item.element_info.name)
                for item in window.descendants()[:300]
            ]
            _ensure_foreground_window(process_id, hwnd)
            control.click_input()
            after = [
                (item.element_info.control_type, item.element_info.name)
                for item in window.descendants()[:300]
            ]
            return {
                "status": "clicked",
                "name": normalized_name,
                "automation_id": normalized_id,
                "verified": before != after,
                "verification": "accessibility_tree_changed" if before != after else "no_visible_change",
            }
        except (BadRequestError, ConflictError):
            raise
        except Exception as exc:
            raise ServiceUnavailableError(
                "Windows UI Automation could not perform or verify the selected action.",
                "ACCESSIBLE_ACTION_FAILED",
            ) from exc


def _ensure_foreground_window(process_id: int, expected_hwnd: int) -> None:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_foreground = user32.GetForegroundWindow
    get_foreground.restype = wintypes.HWND
    hwnd = get_foreground()
    if hwnd != expected_hwnd:
        raise ConflictError(
            "The foreground window changed. Focus the selected app and confirm the action again."
        )
    if process_id not in _window_process_ids(user32, int(hwnd)):
        raise ConflictError(
            "The foreground window no longer belongs to the selected app."
        )


def _send_inputs(user32, inputs: list) -> None:
    native_inputs = (_Input * len(inputs))(*inputs)
    send_input = user32.SendInput
    send_input.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
    send_input.restype = wintypes.UINT
    sent = send_input(len(inputs), native_inputs, ctypes.sizeof(_Input))
    if sent != len(inputs):
        raise ServiceUnavailableError(
            "Windows did not accept the requested input. Check that the selected app "
            "is foreground and running at the same privilege level as Jalora.",
            "APP_INPUT_REJECTED",
        )


def _mouse_input(flags: int, *, mouse_data: int = 0):
    return _Input(
        type=0,
        mi=_MouseInput(
            dx=0,
            dy=0,
            mouseData=mouse_data,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        ),
    )


def _keyboard_input(vk: int, scan: int, flags: int):
    return _Input(
        type=1,
        ki=_KeyboardInput(
            wVk=vk,
            wScan=scan,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        ),
    )


def interact_with_local_app(
    user_id: str,
    app_id: str,
    *,
    action: str,
    x: int | None = None,
    y: int | None = None,
    text: str | None = None,
    key: str | None = None,
    direction: str | None = None,
    amount: int = 3,
) -> dict[str, int | str]:
    if os.name != "nt":
        raise ServiceUnavailableError(
            "Desktop input is available only on Windows.",
            "LOCAL_APP_CONTROL_UNSUPPORTED",
        )
    with _process_lock:
        process_id, expected_hwnd = _app_window_target(user_id, app_id)
        _focus_app_window(process_id, expected_hwnd)
        user32, hwnd, client_rect = _foreground_app_window(
            process_id, expected_hwnd
        )
        if action == "click":
            if (
                x is None
                or y is None
                or not 0 <= x <= 10000
                or not 0 <= y <= 10000
            ):
                raise BadRequestError(
                    "Click coordinates must be between 0 and 10,000."
                )
            width = client_rect.right - client_rect.left
            height = client_rect.bottom - client_rect.top
            if x >= width or y >= height:
                raise BadRequestError(
                    f"Click coordinates must be inside the app client area ({width}x{height})."
                )
            point = ctypes.wintypes.POINT(x, y)
            client_to_screen = user32.ClientToScreen
            client_to_screen.argtypes = [
                ctypes.wintypes.HWND,
                ctypes.POINTER(ctypes.wintypes.POINT),
            ]
            client_to_screen.restype = ctypes.wintypes.BOOL
            if not client_to_screen(hwnd, ctypes.byref(point)):
                raise OSError(ctypes.get_last_error(), "Could not locate the click position.")
            set_cursor = user32.SetCursorPos
            set_cursor.argtypes = [ctypes.c_int, ctypes.c_int]
            set_cursor.restype = ctypes.wintypes.BOOL
            if not set_cursor(point.x, point.y):
                raise OSError(ctypes.get_last_error(), "Could not move the pointer.")
            _ensure_foreground_window(process_id, hwnd)
            _send_inputs(
                user32,
                [
                    _mouse_input(_MOUSEEVENTF_LEFTDOWN),
                    _mouse_input(_MOUSEEVENTF_LEFTUP),
                ],
            )
            return {"status": "clicked", "x": x, "y": y}

        if action == "scroll":
            if (
                x is None
                or y is None
                or not 0 <= x <= 10000
                or not 0 <= y <= 10000
                or direction not in {"up", "down"}
                or not 1 <= amount <= 10
                or text is not None
                or key is not None
            ):
                raise BadRequestError(
                    "Scroll requires in-window x/y coordinates, direction up/down, "
                    "and an amount from 1 to 10."
                )
            width = client_rect.right - client_rect.left
            height = client_rect.bottom - client_rect.top
            if x >= width or y >= height:
                raise BadRequestError(
                    f"Scroll coordinates must be inside the app client area ({width}x{height})."
                )
            point = ctypes.wintypes.POINT(x, y)
            client_to_screen = user32.ClientToScreen
            client_to_screen.argtypes = [
                ctypes.wintypes.HWND,
                ctypes.POINTER(ctypes.wintypes.POINT),
            ]
            client_to_screen.restype = ctypes.wintypes.BOOL
            if not client_to_screen(hwnd, ctypes.byref(point)):
                raise OSError(
                    ctypes.get_last_error(), "Could not locate the scroll position."
                )
            set_cursor = user32.SetCursorPos
            set_cursor.argtypes = [ctypes.c_int, ctypes.c_int]
            set_cursor.restype = ctypes.wintypes.BOOL
            if not set_cursor(point.x, point.y):
                raise OSError(ctypes.get_last_error(), "Could not move the pointer.")
            _ensure_foreground_window(process_id, hwnd)
            delta = _WHEEL_DELTA * amount * (1 if direction == "up" else -1)
            _send_inputs(
                user32,
                [_mouse_input(_MOUSEEVENTF_WHEEL, mouse_data=delta & 0xFFFFFFFF)],
            )
            return {
                "status": "scrolled",
                "x": x,
                "y": y,
                "direction": direction,
                "amount": amount,
            }

        if action == "type":
            if not text:
                raise BadRequestError("Type action requires non-empty text.")
            encoded = text.encode("utf-16-le")
            inputs = []
            for offset in range(0, len(encoded), 2):
                code_unit = int.from_bytes(encoded[offset:offset + 2], "little")
                inputs.append(_keyboard_input(0, code_unit, _KEYEVENTF_UNICODE))
                inputs.append(
                    _keyboard_input(0, code_unit, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP)
                )
            _ensure_foreground_window(process_id, hwnd)
            _send_inputs(user32, inputs)
            return {"status": "typed", "characters": len(text)}

        if action == "key":
            if not key or key.upper() not in _KEYS:
                raise BadRequestError("Unsupported key. Use Enter, Tab, Esc, Backspace, Space, or an arrow.")
            virtual_key = _KEYS[key.upper()]
            _ensure_foreground_window(process_id, hwnd)
            _send_inputs(
                user32,
                [
                    _keyboard_input(virtual_key, 0, 0),
                    _keyboard_input(virtual_key, 0, _KEYEVENTF_KEYUP),
                ],
            )
            return {"status": "key_pressed", "key": key.upper()}

        raise BadRequestError("Unsupported local app action.")


def close_local_app(user_id: str, app_id: str) -> dict[str, int | str]:
    key = (user_id, app_id)
    with _process_lock:
        target = _launched_windows.get(key)
        if target is not None:
            if not _window_target_is_open(target):
                _launched_windows.pop(key, None)
                _shell_launch_targets.pop(key, None)
                _launch_window_baselines.pop(key, None)
                process = _launched_processes.get(key)
                if process is not None and process.poll() is not None:
                    _launched_processes.pop(key, None)
                return {"status": "already_exited", "process_id": target.process_id}
            close_windows = _request_window_close(target.process_id, target.hwnd)
            if close_windows == 0:
                raise ConflictError(
                    "Jalora could not request this selected app window to close."
                )
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and _window_target_is_open(target):
                time.sleep(0.05)
            if not _window_target_is_open(target):
                _launched_windows.pop(key, None)
                _shell_launch_targets.pop(key, None)
                _launch_window_baselines.pop(key, None)
                process = _launched_processes.get(key)
                if process is not None and process.poll() is not None:
                    _launched_processes.pop(key, None)
                return {
                    "status": "closed",
                    "process_id": target.process_id,
                    "windows_notified": close_windows,
                }
            return {
                "status": "close_requested",
                "process_id": target.process_id,
                "windows_notified": close_windows,
            }

        process = _launched_processes.get(key)
        if process is None:
            raise ConflictError(
                "Jalora can close only an app process it launched in this session."
            )
        if process.poll() is not None:
            _launched_processes.pop(key, None)
            _launch_window_baselines.pop(key, None)
            return {"status": "already_exited", "process_id": process.pid}
        close_windows = _request_window_close(process.pid)
        if close_windows == 0:
            raise ConflictError(
                "No visible app window was found. Jalora did not force-terminate it."
            )
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            return {
                "status": "close_requested",
                "process_id": process.pid,
                "windows_notified": close_windows,
            }
        _launched_processes.pop(key, None)
        _launch_window_baselines.pop(key, None)
        return {
            "status": "closed",
            "process_id": process.pid,
            "windows_notified": close_windows,
        }
