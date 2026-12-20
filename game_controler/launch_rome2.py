"""Launch ROME II straight into a disposable copy of a campaign save, with only our mod list.

Safety:
- Backs up %APPDATA%/The Creative Assembly/Rome2/save_games and scripts to backups/<stamp>/ first.
- Never loads the user's save directly: copies it to llm_test_<name>.save and loads that.
- Passes our own llm_bridge_mods.txt (from bridge/install.py), not the user's mod setup.

Usage:
  python game_controler/launch_rome2.py --list-saves
  python game_controler/launch_rome2.py --save "auto_save.save" [--wait 240]
  python game_controler/launch_rome2.py --restore backups/<stamp>
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from bridge.install import IPC_DIR_NAME, MOD_LIST_NAME, status as bridge_status  # noqa: E402
from game_controler.rome2_paths import (  # noqa: E402
    EXPECTED_STEAM_APPID,
    GAME_EXE_NAME,
    detect_game_root,
    is_process_running,
    is_rome2_running,
    save_dir,
    user_data_dir,
)

DISPOSABLE_PREFIX = "llm_test_"
BACKUP_ROOT = REPO_ROOT / "backups"


def build_launch_command(game_root: Path, save_name: str) -> list[str]:
    """Same CA command-line form ATTILA uses (strings verified in Rome II's empire.retail.dll)."""
    return [
        str(game_root / GAME_EXE_NAME),
        "game_startup_mode",
        "campaign_load",
        save_name,
        ";",
        f"{MOD_LIST_NAME};",
    ]


def backup_user_data(stamp: str) -> Path:
    target = BACKUP_ROOT / stamp
    target.mkdir(parents=True, exist_ok=False)
    for name in ("save_games", "scripts"):
        src = user_data_dir() / name
        if src.is_dir():
            shutil.copytree(src, target / name)
    (target / "manifest.json").write_text(json.dumps({
        "source": str(user_data_dir()),
        "created": stamp,
        "files": sorted(str(p.relative_to(target)) for p in target.rglob("*") if p.is_file()),
    }, indent=2), encoding="utf-8")
    return target


def restore_user_data(backup: Path) -> list[str]:
    """Put back every backed-up file and remove our disposable saves. Never deletes user files."""
    if is_rome2_running():
        raise RuntimeError("close Rome2.exe before restoring")
    restored = []
    for name in ("save_games", "scripts"):
        src = backup / name
        if not src.is_dir():
            continue
        for file in src.rglob("*"):
            if file.is_file():
                dst = user_data_dir() / name / file.relative_to(src)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, dst)
                restored.append(str(dst))
    for disposable in save_dir().glob(f"{DISPOSABLE_PREFIX}*.save"):
        disposable.unlink()
        restored.append(f"removed {disposable}")
    return restored


def make_disposable_save(save_name: str) -> str:
    src = save_dir() / save_name
    if not src.is_file():
        raise FileNotFoundError(src)
    if save_name.startswith(DISPOSABLE_PREFIX):
        return save_name
    disposable = DISPOSABLE_PREFIX + save_name.replace(" ", "_")
    shutil.copy2(src, save_dir() / disposable)
    return disposable


def read_new_lines(path: Path, start: int) -> list[str]:
    if not path.is_file():
        return []
    with open(path, "rb") as handle:
        handle.seek(start)
        return handle.read().decode("utf-8", "replace").splitlines()


def wait_for_bridge(game_root: Path, hello_start: int, timeout_s: float) -> dict[str, object]:
    hello = game_root / IPC_DIR_NAME / "hello.txt"
    heartbeat = game_root / IPC_DIR_NAME / "heartbeat.txt"
    deadline = time.monotonic() + timeout_s
    lines: list[str] = []
    while time.monotonic() < deadline:
        lines = read_new_lines(hello, hello_start)
        if any("FirstTickAfterWorldCreated" in line for line in lines) and heartbeat.is_file():
            break
        if not is_rome2_running() and time.monotonic() > deadline - timeout_s + 20:
            return {"ready": False, "reason": "Rome2.exe exited", "hello_lines": lines}
        time.sleep(1.0)
    return {
        "ready": any("FirstTickAfterWorldCreated" in line for line in lines),
        "hello_lines": lines,
        "heartbeat": heartbeat.read_text(encoding="utf-8", errors="replace").strip() if heartbeat.is_file() else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-root", type=Path, default=None)
    parser.add_argument("--list-saves", action="store_true")
    parser.add_argument("--save", help="save file name in the Rome2 save_games folder")
    parser.add_argument("--wait", type=float, default=240.0, help="seconds to wait for the bridge proof")
    parser.add_argument("--restore", type=Path, help="restore user data from this backup folder")
    args = parser.parse_args(argv)

    if args.restore:
        print(json.dumps(restore_user_data(args.restore), indent=2))
        return 0
    if args.list_saves:
        for save in sorted(save_dir().glob("*.save")):
            print(f"{save.stat().st_size}\t{save.name}")
        return 0
    if not args.save:
        parser.error("--save is required")

    game_root = args.game_root or detect_game_root()
    if game_root is None:
        raise SystemExit("ROME II not found; pass --game-root or set ROME2_GAME_ROOT")
    appid = (game_root / "steam_appid.txt").read_text(encoding="utf-8").strip()
    if appid != EXPECTED_STEAM_APPID:
        raise SystemExit(f"steam_appid.txt is {appid!r}, expected {EXPECTED_STEAM_APPID}")
    if is_rome2_running():
        raise SystemExit("Rome2.exe is already running")
    if not is_process_running("steam.exe"):
        raise SystemExit("start Steam and sign in first")
    bridge = bridge_status(game_root)
    if not (bridge["pack_is_ours"] and bridge["pack_up_to_date"] and bridge["mod_list_matches"]):
        raise SystemExit(f"bridge not installed or stale; run python bridge/install.py --install\n{bridge}")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup = backup_user_data(stamp)
    disposable = make_disposable_save(args.save)
    hello = game_root / IPC_DIR_NAME / "hello.txt"
    hello_start = hello.stat().st_size if hello.is_file() else 0
    heartbeat = game_root / IPC_DIR_NAME / "heartbeat.txt"
    if heartbeat.is_file():
        heartbeat.unlink()

    argv_cmd = build_launch_command(game_root, disposable)
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    proc = subprocess.Popen(
        argv_cmd, cwd=str(game_root), creationflags=flags if os.name == "nt" else 0,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    result = {
        "backup": str(backup),
        "disposable_save": disposable,
        "command": argv_cmd,
        "pid": proc.pid,
    }
    result.update(wait_for_bridge(game_root, hello_start, args.wait))
    print(json.dumps(result, indent=2))
    return 0 if result.get("ready") else 1


if __name__ == "__main__":
    raise SystemExit(main())
