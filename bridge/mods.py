"""Active mod packs for the bridge. Nothing here knows any particular mod.

The player's selection is read from the CA launcher and never written. The packs in use are
kept in our own data folder, so the mod list, generated data and terrain all agree.
"""
from __future__ import annotations

import json
import os
import struct
from functools import lru_cache
from pathlib import Path

import app_paths
from tools.rome2_pack import read_pack_index

STOCK_SOURCE_PACK = "data_rome2.pack"
MODES = ("vanilla", "launcher")
_BAD_PATH_CHARS = '";\r\n'


def _selection_file() -> Path:
    return app_paths.data_root() / "mods.json"


def launcher_packs(launcher_dir: Path | None = None) -> list[Path]:
    """Enabled ROME II mods in the order of the CA launcher."""
    folder = launcher_dir or Path(os.environ.get("APPDATA", "")) / "The Creative Assembly" / "Launcher"
    files = sorted(folder.glob("*-moddata.dat"), key=lambda p: p.stat().st_mtime)
    if not files:
        return []
    entries = [m for m in json.loads(files[-1].read_text(encoding="utf-8-sig"))
               if m.get("game") == "rome2" and m.get("active") is True and m.get("packfile")
               and Path(m["packfile"]).name.lower() != "llm_bridge_rome2.pack"]  # ours is always added
    return [Path(m["packfile"]) for m in sorted(entries, key=lambda m: m.get("order") or 0)]


def _resolve_pack_path(pack: Path, game_root: Path | None) -> Path:
    if any(c in str(pack) for c in _BAD_PATH_CHARS) or ".." in pack.parts:
        raise ValueError(f"Unusable mod pack path: {pack}")
    if pack.is_absolute():
        return pack
    root = game_root
    if root is None:
        from game_controler.rome2_paths import detect_game_root
        root = detect_game_root()
    if root is None:
        raise ValueError(f"Unusable mod pack path: {pack}")
    candidates = [root / "data" / pack, root / pack]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def resolve(choice, game_root: Path | None = None) -> list[Path]:
    """Packs for a profile's `mods` value: a mode name or an explicit list of pack paths."""
    if choice in (None, "vanilla"):
        return []
    raw_packs = launcher_packs() if choice == "launcher" else [Path(p) for p in choice]
    packs: list[Path] = []
    for raw in raw_packs:
        pack = _resolve_pack_path(raw, game_root)
        if not pack.is_absolute() or pack.suffix.lower() != ".pack" or any(c in str(pack) for c in _BAD_PATH_CHARS):
            raise ValueError(f"Unusable mod pack path: {pack}")
        if not pack.is_file():
            raise ValueError(f"Mod pack is missing: {pack}")
        packs.append(pack)
    names = [p.name.lower() for p in packs]
    if len(set(names)) != len(names):
        raise ValueError("Two selected mods use the same pack filename.")
    return [p.resolve() for p in packs]


def selected() -> list[Path]:
    """Packs chosen at the last bridge install."""
    try:
        return [Path(p) for p in json.loads(_selection_file().read_text(encoding="utf-8"))["packs"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _stamps(packs: list[Path]) -> list[list[int] | None]:
    return [[p.stat().st_mtime_ns, p.stat().st_size] if p.is_file() else None for p in packs]


def select(packs: list[Path]) -> None:
    path = _selection_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"packs": [str(p) for p in packs], "stamps": _stamps(packs)}, indent=2), encoding="utf-8")


def selection_stamp() -> int:
    """Changes whenever the bridge is installed, so data read from the packs can be cached by it."""
    path = _selection_file()
    return path.stat().st_mtime_ns if path.is_file() else 0


def selection_unchanged() -> bool:
    """False when a selected mod was removed or updated since the last install."""
    packs = selected()
    if not packs:
        return True
    now = _stamps(packs)
    return None not in now and now == json.loads(_selection_file().read_text(encoding="utf-8")).get("stamps")


def mod_list_text(bridge_pack: str, packs: list[Path], game_root: Path) -> str:
    """Our pack first: with a shared path the first listed pack wins, and it wraps the others' script."""
    data = (game_root / "data").resolve()
    folders = dict.fromkeys(p.parent for p in packs if p.parent != data)
    return "".join([*(f'add_working_directory "{f.as_posix()}";\n' for f in folders),
                    f'mod "{bridge_pack}";\n', *(f'mod "{p.name}";\n' for p in packs)])


@lru_cache(maxsize=64)
def _index(path: Path, _modified_ns: int, _size: int) -> dict[str, tuple[int, int]]:
    return {e.path.lower(): (e.offset, e.size) for e in read_pack_index(path).entries}


class PackSet:
    """Files visible to the game: selected mods in order, then the stock pack."""

    def __init__(self, game_root: Path, packs: list[Path] | None = None):
        self.packs = [*(selected() if packs is None else packs), game_root / "data" / STOCK_SOURCE_PACK]
        self.unreadable: set[str] = set()

    def _indexes(self):
        for pack in self.packs:
            stat = pack.stat()
            yield pack, _index(pack, stat.st_mtime_ns, stat.st_size)

    def read(self, name: str) -> bytes:
        name = name.lower()
        for pack, index in self._indexes():
            if name in index:
                offset, size = index[name]
                with pack.open("rb") as stream:
                    stream.seek(offset)
                    return stream.read(size)
        raise KeyError(f"{name} not found in the active packs")

    def table(self, name: str, parse) -> list:
        """Rows of every DB file of one table. Files earlier in name order win on duplicate keys.

        A mod may ship a table version we cannot read. That file is skipped and reported in
        `unreadable`; the stock table must always parse.
        """
        folder = f"db/{name}_tables/"
        indexes = list(self._indexes())
        rows = []
        for path in sorted({p for _, index in indexes for p in index if p.startswith(folder)}):
            try:
                rows += parse(self.read(path))
            except (ValueError, IndexError, struct.error):
                if path in indexes[-1][1] and not any(path in index for _, index in indexes[:-1]):
                    raise
                self.unreadable.add(path)
        return rows
