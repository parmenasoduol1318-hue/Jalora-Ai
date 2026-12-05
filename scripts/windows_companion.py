"""Persistent Windows companion for Jalora remote browser commands.

This process can run independently of the Jalora web page. It currently
supports authorized browser URL opening only. Native application and screen
automation require explicit platform support and are not implied by this script.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


def request_json(
    base_url: str,
    token: str,
    path: str,
    *,
    method: str = "GET",
    body: dict | None = None,
) -> tuple[int, dict | list | None]:
    url = base_url.rstrip("/") + path
    data = None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = response.read()
            return response.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        try:
            detail = json.loads(payload)
        except json.JSONDecodeError:
            detail = {"status": exc.code}
        return exc.code, detail
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, {"error": {"code": "NETWORK_UNAVAILABLE", "details": str(exc)}}


def load_token(args: argparse.Namespace) -> str:
    token = args.token or os.environ.get("JALORA_DEVICE_TOKEN", "")
    if token:
        return token
    if args.non_interactive:
        raise SystemExit("No device token. Set JALORA_DEVICE_TOKEN or pass --token.")
    token = getpass.getpass("Jalora Windows device token: ").strip()
    if not token:
        raise SystemExit("No device token entered.")
    return token


def health_status(base_url: str, token: str) -> tuple[int, dict | list | None]:
    return request_json(base_url, token, "/api/devices/remote-commands/target")


def run(args: argparse.Namespace) -> int:
    token = load_token(args)
    base_url = args.base_url.rstrip("/")
    state_path = Path(args.state_file).expanduser()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    processed: set[str] = set()
    if state_path.exists():
        try:
            processed = set(json.loads(state_path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            processed = set()

    print(f"Jalora Windows companion started: {base_url}", flush=True)
    while True:
        status, payload = health_status(base_url, token)
        if status == 401:
            print("Authentication failed. Re-pair or refresh the device token.", flush=True)
        elif status == 403:
            print("The device is not authorized for remote.browser.open_url.", flush=True)
        elif status == 0:
            print("Jalora is temporarily unreachable; retrying.", flush=True)
        elif status == 200 and isinstance(payload, list):
            for command in payload:
                command_id = str(command.get("id") or "")
                if not command_id or command_id in processed:
                    continue
                decision_status, decision = request_json(
                    base_url,
                    token,
                    f"/api/devices/remote-commands/{command_id}/decision",
                    method="POST",
                    body={"approve": True},
                )
                if decision_status != 200 or not isinstance(decision, dict):
                    continue
                url = str(decision.get("url") or "")
                opened = bool(url and webbrowser.open(url))
                opened_status, _ = request_json(
                    base_url,
                    token,
                    f"/api/devices/remote-commands/{command_id}/opened",
                    method="POST",
                    body={"opened": opened},
                )
                if opened_status == 200:
                    processed.add(command_id)
                    state_path.write_text(
                        json.dumps(sorted(processed), ensure_ascii=False),
                        encoding="utf-8",
                    )
                    print(
                        f"Processed browser command {command_id}: "
                        f"{'opened' if opened else 'failed'}",
                        flush=True,
                    )
        if args.once:
            return 0
        time.sleep(args.interval)


def main() -> int:
    parser = argparse.ArgumentParser(description="Jalora Windows companion")
    parser.add_argument("--base-url", default=os.environ.get("JALORA_BACKEND_URL", ""))
    parser.add_argument("--token", default="")
    parser.add_argument("--interval", type=float, default=5.0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument(
        "--state-file",
        default=str(Path.home() / ".jalora" / "windows-companion.json"),
    )
    args = parser.parse_args()
    if not args.base_url:
        raise SystemExit("Pass --base-url or set JALORA_BACKEND_URL.")
    if args.interval < 1:
        raise SystemExit("--interval must be at least 1 second.")
    try:
        return run(args)
    except KeyboardInterrupt:
        print("Jalora Windows companion stopped.", flush=True)
        return 0


if __name__ == "__main__":
    sys.exit(main())
