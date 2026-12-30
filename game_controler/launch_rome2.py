"""Launch ROME II straight into a disposable copy of a campaign save, with only our mod list.

Safety:
- Backs up the selected save, the auto/quick saves and scripts to backups/<stamp>/ first.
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
import threading
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from bridge.install import IPC_DIR_NAME, MOD_LIST_NAME, status as bridge_status  # noqa: E402
from game_controler.rome2_paths import (  # noqa: E402
    EXPECTED_STEAM_APPID, NEW_CAMPAIGNS,
    GAME_EXE_NAME,
    detect_game_root,
    is_process_running,
    is_rome2_running,
    save_dir,
    user_data_dir,
)

DISPOSABLE_PREFIX = "llm_test_"
LAST_LAUNCH_FILE = "last_launch.json"
STALE_IPC_FILES = ("request.txt", "response.json", "response.json.tmp", "trace.txt")
import app_paths
BACKUP_ROOT = app_paths.data_root() / "backups"


def build_launch_command(game_root: Path, save_name: str) -> list[str]:
    """Same CA command-line form ATTILA uses (strings verified in Rome II's empire.retail.dll)."""
    if save_name in NEW_CAMPAIGNS:
        campaign, player = NEW_CAMPAIGNS[save_name]
        return [str(game_root / GAME_EXE_NAME), "game_startup_mode", "campaign",
                campaign, player, ";", f"{MOD_LIST_NAME};"]
    return [
        str(game_root / GAME_EXE_NAME),
        "game_startup_mode",
        "campaign_load",
        save_name,
        ";",
        f"{MOD_LIST_NAME};",
    ]


def backup_user_data(stamp: str, save_name: str) -> Path:
    """Copy the selected save, the saves the game overwrites by itself, and the scripts folder."""
    target = BACKUP_ROOT / stamp
    (target / "save_games").mkdir(parents=True, exist_ok=False)
    absent_saves = [
        name for name in ("auto_save.save", "Quick Save.save")
        if not (save_dir() / name).is_file()
    ]
    for src in save_dir().glob("*.save"):
        if src.name == save_name or src.name.lower().startswith(("auto_save", "quick")):
            shutil.copy2(src, target / "save_games" / src.name)
    if (user_data_dir() / "scripts").is_dir():
        shutil.copytree(user_data_dir() / "scripts", target / "scripts")
    (target / "manifest.json").write_text(json.dumps({
        "source": str(user_data_dir()),
        "created": stamp,
        "absent_saves": absent_saves,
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
    # Only remove the copy made by this launch and protected saves that were absent before launch.
    manifest = backup / "manifest.json"
    manifest_data = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
    name = manifest_data.get("disposable_save")
    if isinstance(name, str) and Path(name).name == name and name.startswith(DISPOSABLE_PREFIX) and name.endswith(".save"):
        disposable = save_dir() / name
        if disposable.is_file() and not (backup / "save_games" / name).exists():
            disposable.unlink()
            restored.append(f"removed {disposable}")
    for absent_name in manifest_data.get("absent_saves") or []:
        if absent_name in ("auto_save.save", "Quick Save.save"):
            created = save_dir() / absent_name
            if created.is_file() and not (backup / "save_games" / absent_name).exists():
                created.unlink()
                restored.append(f"removed {created}")
    # Steam may finish syncing preferences shortly after the game process exits.
    if manifest.is_file():
        import hashlib
        names = json.loads(manifest.read_text(encoding="utf-8")).get("files", [])
        for attempt in range(3):
            if names:
                time.sleep(1)
            mismatched = []
            for name in names:
                source = (backup / name).resolve()
                dest = (user_data_dir() / name).resolve()
                if not source.is_relative_to(backup.resolve()) or not dest.is_relative_to(user_data_dir().resolve()):
                    raise ValueError("Invalid backup manifest path")
                if not dest.is_file() or hashlib.sha256(source.read_bytes()).digest() != hashlib.sha256(dest.read_bytes()).digest():
                    mismatched.append(name)
            if not mismatched:
                break
            if attempt == 2 or is_rome2_running():
                raise RuntimeError(f"Backup verification failed for {mismatched}")
            for name in mismatched:
                shutil.copy2(backup / name, user_data_dir() / name)
    return restored


def crash_report_dir() -> Path:
    return user_data_dir() / "crash_report"


def recent_crash_dumps(since: float) -> list[Path]:
    folder = crash_report_dir()
    if not folder.is_dir():
        return []
    return [p for p in folder.glob("*.mdmp") if p.stat().st_mtime > since]


def archive_crash_dumps() -> list[str]:
    """Move the game's crash dumps (~65 MB each) out of AppData into backups/crash_reports/."""
    target = BACKUP_ROOT / "crash_reports"
    target.mkdir(parents=True, exist_ok=True)
    moved = []
    folder = crash_report_dir()
    if folder.is_dir():
        for p in folder.iterdir():
            if p.is_file():
                shutil.move(str(p), str(target / p.name))
                moved.append(p.name)
    return moved


def mark_clean_exit(game_root: Path) -> None:
    path = game_root / IPC_DIR_NAME / LAST_LAUNCH_FILE
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        data["clean_exit"] = True
        path.write_text(json.dumps(data), encoding="utf-8")


def _note_clean_exit(proc: subprocess.Popen, game_root: Path, started: float) -> None:
    """Exit code 0 without a crash dump is a normal quit: the next launch needs no recovery start."""
    if proc.wait() == 0 and not recent_crash_dumps(started):
        mark_clean_exit(game_root)


def prune_backups(keep: int = 5) -> None:
    """Delete the oldest launcher backups. Backups without the mark (tests, older versions) stay."""
    marked = sorted(p.parent for p in BACKUP_ROOT.glob("*/manifest.json")
                    if json.loads(p.read_text(encoding="utf-8")).get("auto_prune"))
    for old in marked[:-keep]:
        shutil.rmtree(old, ignore_errors=True)


def close_gracefully(pid: int, timeout_s: float = 60.0) -> bool:
    """taskkill without /F sends WM_CLOSE: Rome II then records a clean exit.
    Works from the main menu; in a campaign it opens a quit dialog instead (seen 2026-12-20)."""
    subprocess.run(["taskkill", "/PID", str(pid)], capture_output=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if not is_rome2_running():
            return True
        time.sleep(1.0)
    return False


def restore_clean_exit_flag(game_root: Path, menu_wait_s: float = 45.0, check_cancel=lambda: None) -> dict[str, object]:
    """After a crash Rome II blocks the next modded start on a 'suspicious pack' dialog
    (mod_question_dlg). Start once with no mods (no dialog), then close gracefully."""
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    proc = subprocess.Popen([str(game_root / GAME_EXE_NAME)], cwd=str(game_root),
                            creationflags=flags if os.name == "nt" else 0,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + menu_wait_s
    try:
        while time.monotonic() < deadline:
            check_cancel()
            time.sleep(0.5)
    except BaseException:  # while loading it ignores a normal close; it holds no campaign
        proc.kill()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            pass
        raise
    closed = close_gracefully(proc.pid)
    if not closed:
        proc.kill()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            pass
        raise RuntimeError(f"ROME II clean-exit recovery (pid {proc.pid}) did not close in time; aborted launch")
    return {"pid": proc.pid, "closed_cleanly": closed, "exit_code": proc.poll()}


def make_disposable_save(save_name: str) -> str:
    src = save_dir() / save_name
    if not src.is_file():
        raise FileNotFoundError(src)
    # Previous test saves may contain progress worth keeping. Reserve the
    # destination exclusively, even when the selected save itself is a copy.
    stem = Path(save_name).stem.removeprefix(DISPOSABLE_PREFIX).replace(" ", "_")
    for number in range(10000):
        suffix = f"_{number}" if number else ""
        dest = save_dir() / f"{DISPOSABLE_PREFIX}{stem}{suffix}.save"
        try:
            output = dest.open("xb")
        except FileExistsError:
            continue
        try:
            with output, src.open("rb") as source:
                shutil.copyfileobj(source, output)
        except Exception:
            dest.unlink(missing_ok=True)
            raise
        return dest.name
    raise FileExistsError("No unused disposable save name")


def read_new_lines(path: Path, start: int) -> list[str]:
    if not path.is_file():
        return []
    with open(path, "rb") as handle:
        handle.seek(start)
        return handle.read().decode("utf-8", "replace").splitlines()


def wait_for_bridge(game_root: Path, hello_start: int, timeout_s: float, check_cancel=lambda: None) -> dict[str, object]:
    hello = game_root / IPC_DIR_NAME / "hello.txt"
    heartbeat = game_root / IPC_DIR_NAME / "heartbeat.txt"
    deadline = time.monotonic() + timeout_s
    lines: list[str] = []
    while time.monotonic() < deadline:
        check_cancel()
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

    result = launch_campaign(args.game_root or detect_game_root(), args.save, args.wait)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ready") else 1


def launch_campaign(game_root: Path | None, save: str, wait: float = 240.0, *,
                    check_cancel=lambda: None, auto_prune: bool = False) -> dict:
    """`check_cancel` raises to stop waiting. `auto_prune` keeps only the newest launcher backups."""
    fresh = save in NEW_CAMPAIGNS
    if not fresh and (Path(save).name != save or not save.lower().endswith(".save") or not (save_dir() / save).is_file()):
        raise ValueError("Select an existing ROME II save filename.")
    if game_root is None:
        raise RuntimeError("ROME II not found; pass --game-root or set ROME2_GAME_ROOT")
    appid = (game_root / "steam_appid.txt").read_text(encoding="utf-8").strip()
    if appid != EXPECTED_STEAM_APPID:
        raise RuntimeError(f"steam_appid.txt is {appid!r}, expected {EXPECTED_STEAM_APPID}")
    if is_rome2_running():
        raise RuntimeError("Rome2.exe is already running")
    if not is_process_running("steam.exe"):
        raise RuntimeError("start Steam and sign in first")
    bridge = bridge_status(game_root)
    if not (bridge["pack_is_ours"] and bridge["pack_up_to_date"] and bridge["mod_list_matches"]):
        raise RuntimeError(f"bridge not installed or stale; run python bridge/install.py --install\n{bridge}")

    ipc = game_root / IPC_DIR_NAME
    last_launch_path = ipc / LAST_LAUNCH_FILE
    last_launch = 0.0
    if last_launch_path.is_file():
        last_launch = float(json.loads(last_launch_path.read_text(encoding="utf-8")).get("time", 0.0))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup = backup_user_data(stamp, save)
    recovery = None
    previous_clean = True
    if last_launch_path.is_file():
        previous_clean = bool(json.loads(last_launch_path.read_text(encoding="utf-8")).get("clean_exit", False))
    # A crash dump OR a session we did not close cleanly (taskkill /F leaves no dump) both make the next
    # modded start block on mod_question_dlg.
    if recent_crash_dumps(last_launch) or not previous_clean:
        # The dumps move away now, so a start stopped halfway must still recover next time.
        last_launch_path.write_text(json.dumps({"time": last_launch, "clean_exit": False}), encoding="utf-8")
        recovery = {"crash_dumps_archived": archive_crash_dumps(),
                    **restore_clean_exit_flag(game_root, check_cancel=check_cancel)}
    for name in STALE_IPC_FILES:
        stale = ipc / name
        if stale.is_file():
            stale.unlink()

    check_cancel()
    disposable = None if fresh else make_disposable_save(save)
    manifest = backup / "manifest.json"
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    metadata.update(disposable_save=disposable, auto_prune=auto_prune)
    manifest.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    if auto_prune:
        prune_backups()
    hello = game_root / IPC_DIR_NAME / "hello.txt"
    hello_start = hello.stat().st_size if hello.is_file() else 0
    heartbeat = game_root / IPC_DIR_NAME / "heartbeat.txt"
    if heartbeat.is_file():
        heartbeat.unlink()

    argv_cmd = build_launch_command(game_root, disposable or save)
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    proc = subprocess.Popen(
        argv_cmd, cwd=str(game_root), creationflags=flags if os.name == "nt" else 0,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    last_launch_path.write_text(json.dumps({"time": time.time(), "pid": proc.pid, "save": disposable, "new_campaign": save if fresh else None,
                                            "clean_exit": False}), encoding="utf-8")
    threading.Thread(target=_note_clean_exit, args=(proc, game_root, time.time()), daemon=True).start()
    result = {
        "recovery": recovery,
        "backup": str(backup),
        "disposable_save": disposable,
        "command": argv_cmd,
        "pid": proc.pid,
    }
    result.update(wait_for_bridge(game_root, hello_start, wait, check_cancel))
    return result


if __name__ == "__main__":
    raise SystemExit(main())
