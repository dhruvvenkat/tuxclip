#!/usr/bin/env python3
"""Clipboard history daemon for Linux desktops."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_MAX_ITEMS = 500
DEFAULT_POLL_INTERVAL = 0.5
DEFAULT_STATE_DIR = Path.home() / ".local" / "share" / "clipboard-history"


@dataclass(frozen=True)
class Backend:
    name: str
    command: list[str]


def get_boot_id() -> str:
    boot_id_path = Path("/proc/sys/kernel/random/boot_id")
    try:
        return boot_id_path.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def get_state_dir() -> Path:
    state_dir = os.environ.get("CLIPBOARD_HISTORY_STATE_DIR")
    if state_dir:
        return Path(state_dir).expanduser()
    return DEFAULT_STATE_DIR


def get_state_file() -> Path:
    return get_state_dir() / "history.json"


def detect_backend() -> Backend:
    session_type = os.environ.get("XDG_SESSION_TYPE", "").lower()
    options: list[Backend] = []

    if session_type == "wayland":
        options.extend(
            [
                Backend("wl-paste", ["wl-paste", "--no-newline"]),
                Backend("xclip", ["xclip", "-selection", "clipboard", "-o"]),
                Backend("xsel", ["xsel", "--clipboard", "--output"]),
            ]
        )
    elif session_type == "x11":
        options.extend(
            [
                Backend("xclip", ["xclip", "-selection", "clipboard", "-o"]),
                Backend("xsel", ["xsel", "--clipboard", "--output"]),
                Backend("wl-paste", ["wl-paste", "--no-newline"]),
            ]
        )
    else:
        options.extend(
            [
                Backend("wl-paste", ["wl-paste", "--no-newline"]),
                Backend("xclip", ["xclip", "-selection", "clipboard", "-o"]),
                Backend("xsel", ["xsel", "--clipboard", "--output"]),
            ]
        )

    for backend in options:
        if shutil.which(backend.command[0]):
            return backend

    raise RuntimeError(
        "No clipboard backend found. Install one of: wl-clipboard, xclip, xsel."
    )


def load_state(expected_boot_id: str) -> list[str]:
    state_file = get_state_file()
    if not state_file.exists():
        return []

    try:
        payload: Any = json.loads(state_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []

    if not isinstance(payload, dict):
        return []

    stored_boot_id = payload.get("boot_id")
    items = payload.get("items")
    if stored_boot_id != expected_boot_id:
        return []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, str)]


def save_state(boot_id: str, items: list[str]) -> None:
    state_dir = get_state_dir()
    state_file = get_state_file()
    state_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "boot_id": boot_id,
        "updated_at": int(time.time()),
        "items": items,
    }
    tmp_file = state_file.with_suffix(".json.tmp")
    tmp_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_file.replace(state_file)


def read_clipboard_text(backend: Backend) -> str | None:
    try:
        result = subprocess.run(
            backend.command,
            check=False,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (subprocess.SubprocessError, OSError):
        return None

    if result.returncode != 0:
        return None
    return result.stdout


def push_item(items: list[str], value: str, max_items: int) -> bool:
    if not value:
        return False
    if items and items[0] == value:
        return False
    items.insert(0, value)
    if len(items) > max_items:
        del items[max_items:]
    return True


def run_daemon(max_items: int, poll_interval: float) -> int:
    if max_items < 1:
        raise ValueError("--max-items must be >= 1")
    if poll_interval <= 0:
        raise ValueError("--poll-interval must be > 0")

    boot_id = get_boot_id()
    items = load_state(boot_id)
    backend = detect_backend()
    last_seen = items[0] if items else None
    keep_running = True

    def stop_handler(signum: int, _frame: Any) -> None:
        nonlocal keep_running
        keep_running = False
        print(f"Stopping clipboard history daemon (signal {signum})", flush=True)

    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)

    print(f"Clipboard backend: {backend.name}", flush=True)
    print(f"Loaded {len(items)} clipboard entries", flush=True)

    while keep_running:
        current_text = read_clipboard_text(backend)
        if current_text is not None and current_text != last_seen:
            if push_item(items, current_text, max_items):
                save_state(boot_id, items)
                last_seen = current_text
                print(f"Saved entry #{len(items)}", flush=True)
        time.sleep(poll_interval)

    save_state(boot_id, items)
    return 0


def print_history() -> int:
    boot_id = get_boot_id()
    items = load_state(boot_id)
    for idx, item in enumerate(items, start=1):
        print(f"{idx:03d}: {item!r}")
    return 0


def clear_history() -> int:
    save_state(get_boot_id(), [])
    print("Clipboard history cleared")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Clipboard history daemon")
    subparsers = parser.add_subparsers(dest="command", required=False)

    run_parser = subparsers.add_parser("run", help="Run daemon")
    run_parser.add_argument("--max-items", type=int, default=DEFAULT_MAX_ITEMS)
    run_parser.add_argument("--poll-interval", type=float, default=DEFAULT_POLL_INTERVAL)

    subparsers.add_parser("show", help="Show current history")
    subparsers.add_parser("clear", help="Clear history")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    command = args.command or "run"

    try:
        if command == "run":
            return run_daemon(args.max_items, args.poll_interval)
        if command == "show":
            return print_history()
        if command == "clear":
            return clear_history()
    except (RuntimeError, ValueError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
