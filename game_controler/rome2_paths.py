"""Locate the Total War: ROME II install and user data folders (stdlib only)."""

from __future__ import annotations

# Display labels double as profile values. Never pass arbitrary profile text to the
# game's command parser as a campaign or faction.
NEW_CAMPAIGNS = {
    "New - Caesar in Gaul (Rome)": ("main_gaul", "gaul_rome"),
    "New - Imperator Augustus (Octavian)": ("main_emperor", "emp_octavian"),
    "New - Grand Campaign (Rome)": ("main_rome", "rom_rome"),
}


import os
import re
import subprocess
from pathlib import Path

GAME_FOLDER_NAME = "Total War Rome II"
GAME_EXE_NAME = "Rome2.exe"
EXPECTED_STEAM_APPID = "214950"
_STEAM_VDF_PATH_RE = re.compile(r'"path"\s+"([^"]+)"')


def steam_library_roots() -> list[Path]:
    roots: list[Path] = []
    if os.name == "nt":
        try:
            import winreg
        except ImportError:
            winreg = None  # type: ignore[assignment]
        if winreg is not None:
            for hive, subkey, value in (
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ):
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        raw, _ = winreg.QueryValueEx(key, value)
                    if isinstance(raw, str) and raw.strip():
                        roots.append(Path(raw.strip()))
                except OSError:
                    continue
    roots += [Path(r"C:\Program Files (x86)\Steam"), Path(r"C:\Program Files\Steam")]

    expanded: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        for path in [root, *_vdf_libraries(root)]:
            key = str(path).lower()
            if key not in seen:
                seen.add(key)
                expanded.append(path)
    return expanded


def _vdf_libraries(steam_root: Path) -> list[Path]:
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    try:
        text = vdf.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    return [Path(m.group(1).replace("\\\\", "\\")) for m in _STEAM_VDF_PATH_RE.finditer(text)]


def detect_game_root() -> Path | None:
    """ROME2_GAME_ROOT env var, then every Steam library. None if not found."""
    env_root = os.environ.get("ROME2_GAME_ROOT", "").strip().strip('"')
    if env_root:
        return Path(env_root)
    for lib in steam_library_roots():
        candidate = lib / "steamapps" / "common" / GAME_FOLDER_NAME
        if (candidate / GAME_EXE_NAME).is_file():
            return candidate
    return None


def default_game_root() -> Path:
    """Path-valued default for ATTILA interfaces that require a Path even offline."""
    return detect_game_root() or Path(r"C:\Program Files (x86)\Steam\steamapps\common") / GAME_FOLDER_NAME


def user_data_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / "The Creative Assembly" / "Rome2"


def save_dir() -> Path:
    return user_data_dir() / "save_games"


def _win32_is_process_running(image_name: str) -> bool | None:
    """Fast Toolhelp32 process check (no subprocess spawn); returns None if Win32 API fails."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        TH32CS_SNAPPROCESS = 0x00000002
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32FirstW.restype = wintypes.BOOL
        kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        kernel32.Process32NextW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == INVALID_HANDLE_VALUE:
            return None
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            target = image_name.lower()
            ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                if entry.szExeFile.lower() == target:
                    return True
                ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
            return False
        finally:
            kernel32.CloseHandle(snap)
    except Exception:
        return None


def is_process_running(image_name: str) -> bool:
    if os.name != "nt":
        return False
    fast = _win32_is_process_running(image_name)
    if fast is not None:
        return fast
    try:
        out = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {image_name}", "/NH"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return image_name.lower() in out.lower()


def is_rome2_running() -> bool:
    return is_process_running(GAME_EXE_NAME)
