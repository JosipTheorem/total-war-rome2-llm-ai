"""Additive, reversible installer for the ROME II LLM bridge.

Installs (and only ever touches) these paths inside the game root:
  data/llm_bridge_rome2.pack   our mod pack (mod type; not auto-loaded, only via our mod list)
  llm_bridge_mods.txt          our mod list, passed on the Rome2.exe command line
  llm_bridge/                  IPC/proof folder written by the Lua bridge

The pack overrides lua_scripts/all_scripted.lua with the stock file from the game's own
data_rome2.pack plus a guarded require of lua_scripts/llm_bridge.lua. Stock content is read
from the user's install at build time and is never committed to this repo.

Usage:
  python bridge/install.py --status
  python bridge/install.py --install
  python bridge/install.py --uninstall
  python bridge/install.py --lua-only     (refresh hot-reloaded handlers; game may be running)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

_SOURCE_ROOT = Path(__file__).resolve().parents[1]
if str(_SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(_SOURCE_ROOT))

import app_paths

REPO_ROOT = app_paths.bundle_root()
from bridge import mods  # noqa: E402
from bridge.names import names, names_lua  # noqa: E402
from bridge.recruitment import recruitment_lua, recruitment_incidents  # noqa: E402
from game_controler.rome2_paths import detect_game_root, is_rome2_running  # noqa: E402
from tools.rome2_pack import build_pack_bytes, read_pack_index  # noqa: E402

PACK_NAME = "llm_bridge_rome2.pack"
MOD_LIST_NAME = "llm_bridge_mods.txt"
IPC_DIR_NAME = "llm_bridge"
OWNER_MARKER_PATH = "llm_bridge/installed_by_total_war_rome2_ai.txt"
OWNER_MARKER_TEXT = b"Installed by total-war-rome2-llm-ai bridge/install.py. Safe to delete with --uninstall.\n"
STOCK_SOURCE_PACK = mods.STOCK_SOURCE_PACK
ALL_SCRIPTED_PATH = "lua_scripts/all_scripted.lua"
BRIDGE_LUA_SOURCE = REPO_ROOT / "bridge" / "lua" / "llm_bridge.lua"
LIVE_LUA_SOURCE_DIR = REPO_ROOT / "bridge" / "lua" / "live"

HOOK_BEGIN = "-- >>> llm_bridge hook (total-war-rome2-llm-ai) >>>"
HOOK_LUA = (
    "\r\n" + HOOK_BEGIN + "\r\n"
    "do\r\n"
    "  pcall(function() _G.LLM_BRIDGE_HOOK_ENV = getfenv(1) end)\r\n"
    "  local ok = pcall(require, \"data.lua_scripts.llm_bridge\")\r\n"
    "  if not ok then pcall(require, \"lua_scripts.llm_bridge\") end\r\n"
    "end\r\n"
    "-- <<< llm_bridge hook <<<\r\n"
)


def mod_list_text(game_root: Path) -> str:
    return mods.mod_list_text(PACK_NAME, mods.selected(), game_root)


def mod_list_is_ours(text: str) -> bool:
    return f'mod "{PACK_NAME}";' in text.splitlines()


def build_bridge_pack(game_root: Path) -> bytes:
    packs = mods.PackSet(game_root)
    stock = packs.read(ALL_SCRIPTED_PATH)  # a mod's own version when it ships one
    if HOOK_BEGIN.encode() in stock:
        raise RuntimeError("stock all_scripted.lua already contains our hook; refusing to double-wrap")
    files = {
        ALL_SCRIPTED_PATH: stock + HOOK_LUA.encode("utf-8"),
        "lua_scripts/llm_bridge.lua": BRIDGE_LUA_SOURCE.read_bytes(),
        OWNER_MARKER_PATH: OWNER_MARKER_TEXT,
    }
    files.update(recruitment_incidents(packs))
    # A zero header timestamp makes Rome II log the pack as "suspicious (out-of-date mod)", and after an
    # unclean exit it then blocks startup on a warning window. Use the game DLL's mtime so the pack is
    # never older than the build, while staying deterministic between installs.
    stamp = int((game_root / "empire.retail.dll").stat().st_mtime)
    return build_pack_bytes(files, timestamp=stamp)


def pack_is_ours(pack_path: Path) -> bool:
    try:
        index = read_pack_index(pack_path)
    except (OSError, ValueError):
        return False
    return any(entry.path.lower() == OWNER_MARKER_PATH for entry in index.entries)


def conflicting_packs(game_root: Path) -> list[str]:
    """Other packs in data/ that also override lua_scripts/all_scripted.lua (e.g. ConsulScriptum)."""
    stock = {"data.pack", "data_rome2.pack", PACK_NAME}
    found = []
    for pack in sorted((game_root / "data").glob("*.pack")):
        if pack.name.lower() in stock:
            continue
        try:
            index = read_pack_index(pack)
        except (OSError, ValueError):
            continue
        if any(entry.path.lower() == ALL_SCRIPTED_PATH for entry in index.entries):
            found.append(pack.name)
    return found


def status(game_root: Path) -> dict[str, object]:
    mods_ok = mods.selection_unchanged()
    pack = game_root / "data" / PACK_NAME
    mod_list = game_root / MOD_LIST_NAME
    return {
        "game_root": str(game_root),
        "pack_exists": pack.is_file(),
        "pack_is_ours": pack.is_file() and pack_is_ours(pack),
        "pack_up_to_date": mods_ok and pack.is_file() and pack.read_bytes() == build_bridge_pack(game_root),
        "mod_list_exists": mod_list.is_file(),
        "mod_list_matches": mod_list.is_file() and mod_list.read_text(encoding="utf-8") == mod_list_text(game_root),
        "ipc_dir_exists": (game_root / IPC_DIR_NAME).is_dir(),
        "live_lua_up_to_date": live_lua_up_to_date(game_root),
        "conflicting_all_scripted_packs": conflicting_packs(game_root),
        "rome2_running": is_rome2_running(),
    }


_SETTLEMENT_KEY_RE = re.compile(rb"settlement:([A-Za-z0-9_]+)(?::([A-Za-z0-9_]+))?")


def settlement_addresses(game_root: Path) -> dict[str, str]:
    """region_key -> settlement key, read from the user's own active packs (never committed).
    Rows hold "settlement:<region_key>:<settlement_key>"; older campaign rows without a
    settlement part use an empty suffix."""
    found: dict[str, str] = {}
    for m in mods.PackSet(game_root).table("campaign_map_settlements", _SETTLEMENT_KEY_RE.finditer):
        key, value = m.group(1).decode(), (m.group(2) or b"").decode()
        found[key] = found.get(key) or value
    return found


def settlement_keys_lua(mapping: dict[str, str]) -> str:
    lines = ["-- Generated by bridge/install.py from the local game packs. Do not edit.", "return {"]
    lines += [f'    ["{region}"] = "{key}",' for region, key in sorted(mapping.items())]
    lines.append("}")
    return "\n".join(lines) + "\n"


NATIVE_DLL = REPO_ROOT / "bridge/native/build/rome2.dll"


def native_files(game_root: Path) -> dict[Path, bytes]:
    ipc = game_root / IPC_DIR_NAME
    loader = ipc / "lua/native_path.lua"
    if not NATIVE_DLL.is_file():
        return {loader: b"return nil\n"}
    payload = NATIVE_DLL.read_bytes()
    name = "rome2_" + hashlib.sha256(payload).hexdigest()[:12] + ".dll"
    return {ipc / name: payload, loader: f'return "{name}"\n'.encode()}


def install_live_lua(game_root: Path) -> list[str]:
    """Copy the hot-reloaded handler files into <game root>/llm_bridge/lua/ (safe while running)."""
    target = game_root / IPC_DIR_NAME / "lua"
    target.mkdir(parents=True, exist_ok=True)
    copied = []
    expected_native = native_files(game_root)
    for path, data in expected_native.items():
        if path.resolve() != game_root.resolve() / path.relative_to(game_root):
            raise RuntimeError("Redirected native bridge file")
        if path.exists() and path.read_bytes() == data:
            continue
        if path.suffix == ".dll" and path.exists():
            raise RuntimeError("Unexpected native bridge DLL contents")
        path.write_bytes(data)
        copied.append(path.name)
    if not is_rome2_running():
        keep_dlls = {p.name for p in expected_native if p.suffix == ".dll"}
        for stale in (game_root / IPC_DIR_NAME).glob("rome2_*.dll"):
            if stale.name not in keep_dlls:
                try:
                    stale.unlink()
                except OSError:
                    pass
    for src in sorted(LIVE_LUA_SOURCE_DIR.glob("*.lua")):
        (target / src.name).write_bytes(src.read_bytes())
        copied.append(src.name)
    attila_dir = target / "attila"
    attila_dir.mkdir(exist_ok=True)
    for which in ("reader", "writer"):
        src = REPO_ROOT / f"state_{which}" / "scripting.lua"
        (attila_dir / f"state_{which}.lua").write_bytes(src.read_bytes())
        copied.append(f"attila/state_{which}.lua")
    for folder in (app_paths.state_reader_dir(), app_paths.state_writer_dir()):
        folder.mkdir(parents=True, exist_ok=True)
    (game_root / IPC_DIR_NAME / "config.lua").write_text(runtime_config(), encoding="utf-8")
    copied.append("config.lua (generated)")
    (target / "settlement_keys.lua").write_text(settlement_keys_lua(settlement_addresses(game_root)), encoding="utf-8")
    copied.append("settlement_keys.lua (generated)")
    packs = mods.PackSet(game_root)
    roster = recruitment_lua(packs)
    (target / "recruitment.lua").write_text(roster, encoding="utf-8")
    copied.append("recruitment.lua (generated)")
    (target / "names.lua").write_text(names_lua(names(packs, game_root)), encoding="utf-8")
    copied.append("names.lua (generated)")
    (target / "mods_stamp.txt").write_text(str(mods.selection_stamp()), encoding="utf-8")
    copied += [f"skipped unreadable mod table {path}" for path in sorted(packs.unreadable)]
    return copied


def runtime_config() -> str:
    reader_dir = app_paths.state_reader_dir().as_posix()
    writer_dir = app_paths.state_writer_dir().as_posix()
    return ("-- Generated by bridge/install.py\n"
            f'return {{ autoboot_attila = true, which = "both", state_reader_dir = "{reader_dir}", '
            f'state_writer_dir = "{writer_dir}", '
            # Scripted grants would bypass a mod's own manpower and army rules.
            f'native_recruitment_only = {str(bool(mods.selected())).lower()} }}\n')


def live_lua_up_to_date(game_root: Path) -> bool:
    if not mods.selection_unchanged():
        return False
    target = game_root / IPC_DIR_NAME / "lua"
    stamp_file = target / "mods_stamp.txt"
    if not stamp_file.is_file() or stamp_file.read_text(encoding="utf-8", errors="replace").strip() != str(mods.selection_stamp()):
        return False
    for path, data in native_files(game_root).items():
        if not path.is_file() or path.read_bytes() != data:
            return False
    config = target.parent / "config.lua"
    if not config.is_file() or config.read_text(encoding="utf-8") != runtime_config():
        return False
    for role in ("reader", "writer"):
        src_lua = REPO_ROOT / f"state_{role}" / "scripting.lua"
        copied = target / "attila" / f"state_{role}.lua"
        if not src_lua.is_file() or not copied.is_file() or copied.read_bytes() != src_lua.read_bytes():
            return False
    if not all((target / name).is_file() for name in ("settlement_keys.lua", "recruitment.lua", "names.lua")):
        return False
    return all(
        (target / src.name).is_file() and (target / src.name).read_bytes() == src.read_bytes()
        for src in LIVE_LUA_SOURCE_DIR.glob("*.lua")
    )


def install(game_root: Path, packs: list[Path] | None = None) -> dict[str, object]:
    """Install for the given mod packs; None keeps the current selection."""
    if is_rome2_running():
        raise RuntimeError("Rome2.exe is running; close it before installing the pack")
    pack = game_root / "data" / PACK_NAME
    if pack.exists() and not pack_is_ours(pack):
        raise RuntimeError(f"{pack} exists and is not ours; refusing to overwrite")
    mod_list = game_root / MOD_LIST_NAME
    if mod_list.exists() and not mod_list_is_ours(mod_list.read_text(encoding="utf-8", errors="replace")):
        raise RuntimeError(f"{mod_list} exists with foreign content; refusing to overwrite")
    selection = mods._selection_file()
    previous = selection.read_bytes() if selection.is_file() else None
    mods.select(mods.selected() if packs is None else packs)
    try:
        return _install_files(game_root, pack, mod_list)
    except Exception:
        if previous is None:
            selection.unlink(missing_ok=True)
        else:
            selection.write_bytes(previous)
        raise


def _install_files(game_root: Path, pack: Path, mod_list: Path) -> dict[str, object]:
    payload = build_bridge_pack(game_root)
    ipc = game_root / IPC_DIR_NAME
    live = ipc / "lua"
    files = [*native_files(game_root), pack, mod_list, ipc / "config.lua", live / "settlement_keys.lua", live / "recruitment.lua", live / "names.lua",
             *(live / src.name for src in LIVE_LUA_SOURCE_DIR.glob("*.lua")),
             *(live / "attila" / f"state_{role}.lua" for role in ("reader", "writer"))]
    if any(path.resolve() != game_root.resolve() / path.relative_to(game_root) for path in files):
        raise RuntimeError("Refusing to overwrite redirected bridge files.")
    before = {path: path.read_bytes() if path.exists() else None for path in files}
    try:
        install_live_lua(game_root)
        pack.write_bytes(payload)
        mod_list.write_text(mod_list_text(game_root), encoding="utf-8", newline="\n")
    except Exception:
        for path, data in before.items():
            if data is None:
                path.unlink(missing_ok=True)
            elif not path.exists() or path.read_bytes() != data:
                path.write_bytes(data)
        raise
    return status(game_root)


def uninstall(game_root: Path) -> dict[str, object]:
    if is_rome2_running():
        raise RuntimeError("Rome2.exe is running; close it before uninstalling")
    pack = game_root / "data" / PACK_NAME
    if pack.exists():
        if not pack_is_ours(pack):
            raise RuntimeError(f"{pack} is not ours; leaving it alone")
        pack.unlink()
    mod_list = game_root / MOD_LIST_NAME
    if mod_list.exists() and mod_list_is_ours(mod_list.read_text(encoding="utf-8", errors="replace")):
        mod_list.unlink()
    # The logs in the IPC folder stay. Our scripts and native helpers go.
    ipc = game_root / IPC_DIR_NAME
    if ipc.is_dir() and ipc.resolve() == game_root.resolve() / IPC_DIR_NAME:
        shutil.rmtree(ipc / "lua", ignore_errors=True)
        for path in ipc.glob("rome2_*.dll"):
            path.unlink()
    return status(game_root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true")
    group.add_argument("--install", action="store_true")
    group.add_argument("--uninstall", action="store_true")
    group.add_argument("--lua-only", action="store_true", help="only refresh llm_bridge/lua/*.lua (game may run)")
    parser.add_argument("--game-root", type=Path, default=None)
    args = parser.parse_args(argv)
    game_root = args.game_root or detect_game_root()
    if game_root is None:
        print("ROME II not found; pass --game-root or set ROME2_GAME_ROOT", file=sys.stderr)
        return 2
    if args.lua_only:
        result = {"copied": install_live_lua(game_root), **status(game_root)}
    elif args.install:
        result = install(game_root)
    elif args.uninstall:
        result = uninstall(game_root)
    else:
        result = status(game_root)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
