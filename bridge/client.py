"""Python side of the ROME II file IPC bridge.

Usage:
  python bridge/client.py ping
  python bridge/client.py api   [--out research/rome2/dumps/api.json]
  python bridge/client.py state [--out research/rome2/dumps/state.json]
  python bridge/client.py events [--args since=10]
"""

from __future__ import annotations

import argparse
import json
import msvcrt
import os
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from bridge.install import IPC_DIR_NAME  # noqa: E402
from game_controler.rome2_paths import detect_game_root  # noqa: E402


# The bridge writes its heartbeat about every five seconds. Movies last up to a few minutes.
HEARTBEAT_LIMIT_S = 7.5
MOVIE_LIMIT_S = 360.0


def ipc_dir(game_root: Path | None = None) -> Path:
    root = game_root or detect_game_root()
    if root is None:
        raise RuntimeError("ROME II not found; set ROME2_GAME_ROOT")
    return root / IPC_DIR_NAME


def keep_waiting(deadline: float, started: float) -> float | None:
    """A later deadline while the game runs but its scripts do not, as during a movie.

    Both values are time.monotonic(). None means that the wait is over.
    """
    from game_controler.start_game_continue.launch_continue import is_rome2_running

    now = time.monotonic()
    if now < deadline:
        return deadline
    if now - started > MOVIE_LIMIT_S:
        return None
    try:
        silent_s = time.time() - (ipc_dir() / "heartbeat.txt").stat().st_mtime
    except (OSError, RuntimeError):
        return None
    return now + 1.0 if silent_s > HEARTBEAT_LIMIT_S and is_rome2_running() else None


def _write_text_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        for attempt in range(10):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.02)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def _exclusive(folder: Path, op: str, timeout_s: float):
    """One request at a time. The app, the worker and tools share the same two files."""
    folder.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout_s
    with (folder / "request.lock").open("a+b") as handle:
        while True:
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"another program kept the bridge busy, {op} was not sent") from None
                time.sleep(0.02)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def request(op: str, args: str = "", *, timeout_s: float = 30.0, game_root: Path | None = None) -> dict[str, Any]:
    """Write request.txt and wait for response.json carrying the same request id."""
    folder = ipc_dir(game_root)
    with _exclusive(folder, op, timeout_s):
        return _exchange(folder, op, args, timeout_s)


def _exchange(folder: Path, op: str, args: str, timeout_s: float) -> dict[str, Any]:
    req_id = uuid.uuid4().hex
    _write_text_atomic(folder / "request.txt", f"{req_id}|{op}|{args}")
    response_path = folder / "response.json"
    deadline = time.monotonic() + timeout_s
    last_sig = None
    while time.monotonic() < deadline:
        try:
            st = response_path.stat()
            sig = (st.st_mtime_ns, st.st_size)
        except OSError:
            sig = None
        if sig is not None and sig != last_sig:
            last_sig = sig
            try:
                data = json.loads(response_path.read_text(encoding="utf-8", errors="replace"))
            except (OSError, json.JSONDecodeError):
                last_sig = None
                data = None
            if isinstance(data, dict) and data.get("request_id") == req_id:
                return data
        time.sleep(0.05)
    raise TimeoutError(f"no response to {op} within {timeout_s}s (is the campaign loaded and ticking?)")


def answer_peace(offer_id: str, decision: str, *, confirm_s: float = 5.0, **kwargs) -> dict:
    """Answer an AI peace offer once. Acceptance is reported only after the war has ended."""
    data = request("peace_offers", f"id={offer_id};decision={decision}", **kwargs)
    if decision != "accept" or not data.get("ok"):
        return data
    deadline = time.monotonic() + confirm_s
    while time.monotonic() < deadline:
        if request("peace_offers", f"verify={offer_id}", **kwargs).get("confirmed"):
            return data
        time.sleep(0.3)
    return {**data, "ok": False, "error": "Peace was not confirmed. Check the treaty in game."}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("op")
    parser.add_argument("--args", default="")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)
    started = time.monotonic()
    data = request(args.op, args.args, timeout_s=args.timeout)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out} ({len(text)} chars) in {time.monotonic() - started:.2f}s ok={data.get('ok')}")
    else:
        print(text)
    return 0 if data.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
