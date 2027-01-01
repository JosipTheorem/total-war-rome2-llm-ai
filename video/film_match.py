"""Filmed LLM campaign match runner for Total War: ROME II (two or more LLM sides).

Uses a match JSON (`--match video/matches/<name>.json`) with ATTILA-compatible keys:
  sides, base_save, disposable_save, mods, prompt_file, rival_goal / team_goal,
  goal_turns, ally_lock, isolate_sides, observer_peace_every_s, imperial_mode,
  center_region, pan_waypoints, pan_shots, pan_camera, colour_score_min,
  plan_ahead, front_agent_mode, strategic_thinking, treaty_rules.
Each side may have its own `prompt_file` and `extra_prompt`. rival_goal, team_goal, ally_lock and
isolate_sides need exactly two sides.

Operating procedure: video/AI_VS_AI_MATCH_RUNBOOK.md.
"""

from __future__ import annotations

import argparse
import colorsys
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "state_writer"))
sys.path.insert(0, str(REPO_ROOT / "video"))

import app_paths  # noqa: E402
import obs_auto_film as obs_mod  # noqa: E402
import write as sw  # noqa: E402
from ai_agent import usage_limits  # noqa: E402
from ai_agent.faction_ai import config, run_turn as rt_mod, watch_turns as wt  # noqa: E402
from bridge import client as bridge_client, install as bridge_install, ui_actions  # noqa: E402
from game_controler import launch_rome2, rome2_paths  # noqa: E402
from game_controler.end_turn.end_turn import _find_attila_hwnd as _find_game_window  # noqa: E402
from game_controler.end_turn.observer_turn import (  # noqa: E402
    clear_popups as _clear_observer_popups, end_observer_turn as _end_observer_turn, turn_status as _turn_status,
)

OBS_EXE = Path(r"C:\Program Files\obs-studio\bin\64bit\obs64.exe")
OUT_DIR = REPO_ROOT / "video" / "rome_vs_carthage"
BASE_SAVE = "Arverni_test.save"
DISPOSABLE_SAVE = "llm_test_film_match.save"
MODS_SPEC: str | list[str] = "vanilla"
PROMPT_FILE = REPO_ROOT / "ai_agent" / "faction_ai" / "prompts" / "archetype_legend_of_total_war.txt"
SIDE_A = "rom_rome"
SIDE_B = "rom_carthage"
SIDES: list[str] = [SIDE_A, SIDE_B]  # every LLM side; SIDE_A and SIDE_B are the first two
AI_MAP = {
    SIDE_A: config.AISettings(agent="claude", model="haiku", thinking="low"),
    SIDE_B: config.AISettings(agent="claude", model="haiku", thinking="low"),
}
CENTER_REGION = "rom_italia_latium"
PAN_WAYPOINTS = [
    "rom_italia_latium",
    "rom_italia_samnium",
    "rom_magna_graecia_bruttium",
    "rom_magna_graecia_lilybaion",
    "rom_africa_zeugitana",
]
PAN_SHOTS: list[dict[str, Any]] = []
PAN_CAMERA: dict[str, Any] = {"zoom": 0.65, "d": 0.65, "b": 0.0, "h": 0.5}
PAN_DURATION_S = 14.0
PROMPT_BY_FACTION: dict[str, Path] = {}

RIVAL_GOAL_AGGRESSIVE = (
    "\n- Match objective: your main rival is {rival_name} ({rival_key}) and this campaign is a duel: "
    "you are kept at peace with every other faction, so all your armies can fight the rival. The final goal "
    "is to destroy them by taking all their settlements. Waiting is losing: do not spend turn after turn only "
    "building walls or holding armies in cities. Every turn, move at least one army toward the rival or attack: "
    "besiege or assault their nearest settlement, or attack their field army, whenever your force (with "
    "reinforcements) is at least roughly equal. If you are not strong enough yet, recruit and merge armies this "
    "turn and march next turn. Spend your gold on troops for the war. Do not declare war on any other "
    "faction: every army you have is for the rival.\n"
)

RIVAL_GOAL = (
    "\n- Match objective: your main rival is {rival_name} ({rival_key}). The final goal of this "
    "campaign is to defeat them: take their settlements until their faction is destroyed. Do not "
    "tunnel-vision on them: keep enough defence against your other neighbours, use diplomacy to keep "
    "secondary fronts quiet, and take other cheap opportunities when they make you stronger for the "
    "war against your rival.\n"
)

ALLY_DEFEND_GOAL = (
    "\n- Match objective: you and {ally_name} ({ally_key}) are partners in this campaign, played by "
    "another AI. Together you must survive {goal_turns} turns. Success means both of you are still alive "
    "at the end, holding as many of your core provinces as possible. You are kept at peace with each other "
    "(war between you is locked). Defend: hold your core cities, keep field armies where invaders actually "
    "come, and give up indefensible frontier provinces rather than lose armies for them. Do not take your "
    "partner's settlements. Coordinate through diplomacy (trade, defensive or military alliance, gold "
    "when one of you is in danger) and fight the invaders that threaten either of you. Keep the "
    "economy positive and don't let armies sit idle while a neighbour burns your lands.\n"
)

GOAL_TURNS = 100
ALLY_LOCK = False
IMPERIAL_MODE = "hybrid"
COLOUR_SCORE_MIN = 0.08
OBSERVER_PEACE_EVERY_S = 0.0
ISOLATE_SIDES = False
PLAN_AHEAD: str = config.PLAN_AHEAD

CAPTURE_SCENE = "ROME II LLM AI capture"
CAPTURE_INPUT = "ROME II window (LLM AI)"

MAP_TOGGLE_HUD = "layout/radar_things/radar_parent/button_tactical_map"
MAP_TOGGLE_OPEN = "campaign_tactical_map/tactical_hud/radar_menu/button_tactical_map"
MAP_OWNER_BTN = "campaign_tactical_map/tactical_hud/radar_menu/radar_mode_toggles/radar"
MAP_DIPLO_BTN = "campaign_tactical_map/tactical_hud/radar_menu/radar_mode_toggles/diplomacy_status"


def _apply_match(match_path: Path, out_dir: Path) -> None:
    """Load match settings from JSON (ATTILA-compatible keys plus ROME II `mods` and `pan_shots`)."""
    global BASE_SAVE, DISPOSABLE_SAVE, MODS_SPEC, PROMPT_FILE, SIDE_A, SIDE_B, SIDES, AI_MAP, PLAN_AHEAD
    global CENTER_REGION, PAN_WAYPOINTS, PAN_SHOTS, PAN_CAMERA, PAN_DURATION_S
    global COLOUR_SCORE_MIN, OBSERVER_PEACE_EVERY_S, ISOLATE_SIDES, ALLY_LOCK, GOAL_TURNS, IMPERIAL_MODE

    m = json.loads(match_path.read_text(encoding="utf-8"))
    sides = m["sides"]
    SIDES = [s["faction"] for s in sides]
    if len(SIDES) < 2 or len(set(SIDES)) != len(SIDES):
        raise ValueError("match needs at least two different sides")
    SIDE_A, SIDE_B = SIDES[:2]
    if len(SIDES) > 2:
        two_only = [k for k in ("rival_goal", "team_goal", "ally_lock", "isolate_sides") if m.get(k)]
        if two_only:
            raise ValueError(f"{', '.join(two_only)} need exactly two sides; this match has {len(SIDES)}")
    AI_MAP = {
        s["faction"]: config.AISettings(agent=s["agent"], model=s.get("model"), thinking=s.get("thinking"))
        for s in sides
    }
    BASE_SAVE = m.get("base_save", BASE_SAVE)
    DISPOSABLE_SAVE = m.get("disposable_save", DISPOSABLE_SAVE)
    if "mods" in m:
        MODS_SPEC = m["mods"]
    elif m.get("used_mods"):
        # Support ATTILA's used_mods key if pointed to a pack list or vanilla marker
        um = str(m["used_mods"]).strip()
        MODS_SPEC = "vanilla" if "vanilla" in um.lower() else um
    if m.get("prompt_file"):
        PROMPT_FILE = (REPO_ROOT / m["prompt_file"]).resolve()
    CENTER_REGION = m.get("center_region", CENTER_REGION)
    PAN_WAYPOINTS = list(m.get("pan_waypoints") or PAN_WAYPOINTS)
    PAN_SHOTS = list(m.get("pan_shots") or [])
    if isinstance(m.get("pan_camera"), dict):
        PAN_CAMERA = {**PAN_CAMERA, **m["pan_camera"]}
    if m.get("pan_duration"):
        PAN_DURATION_S = float(m["pan_duration"])
    COLOUR_SCORE_MIN = float(m.get("colour_score_min", COLOUR_SCORE_MIN))
    OBSERVER_PEACE_EVERY_S = float(m.get("observer_peace_every_s", OBSERVER_PEACE_EVERY_S))
    ISOLATE_SIDES = bool(m.get("isolate_sides", ISOLATE_SIDES))
    ALLY_LOCK = bool(m.get("ally_lock", ALLY_LOCK))
    GOAL_TURNS = int(m.get("goal_turns", GOAL_TURNS))
    IMPERIAL_MODE = str(m.get("imperial_mode", IMPERIAL_MODE))
    if IMPERIAL_MODE not in ("hybrid", "full", "council", "auto"):
        raise ValueError(f"bad imperial_mode {IMPERIAL_MODE!r}")
    PLAN_AHEAD = str(m.get("plan_ahead", PLAN_AHEAD))
    if PLAN_AHEAD not in config.PLAN_AHEAD_MODES:
        raise ValueError(f"bad plan_ahead {PLAN_AHEAD!r}")
    config.FRONT_AGENT_MODE = str(m.get("front_agent_mode", config.FRONT_AGENT_MODE))
    if config.FRONT_AGENT_MODE not in config.FRONT_AGENT_MODES:
        raise ValueError(f"bad front_agent_mode {config.FRONT_AGENT_MODE!r}")
    treaty_rules = m.get("treaty_rules", "attitude")
    if treaty_rules not in ("attitude", "interest"):
        raise ValueError(f"bad treaty_rules {treaty_rules!r}")
    config.PLAYER_IS_OBSERVER = True
    config.LETTERS_BY_CHARACTER = bool(m.get("letters_by_character"))
    config.COURT_HISTORY_TURNS = int(m.get("court_history_turns", config.COURT_HISTORY_TURNS))
    config.TREATY_INTEREST_FACTIONS = frozenset(SIDES if treaty_rules == "interest" else ())
    config.STRATEGIC_THINKING = m.get("strategic_thinking", config.STRATEGIC_THINKING)
    if ISOLATE_SIDES and ALLY_LOCK:
        raise ValueError("isolate_sides (duel) and ally_lock (partners) cannot both be on")
    if not PROMPT_FILE.is_file():
        raise FileNotFoundError(f"match file points to a missing prompt_file: {PROMPT_FILE}")

    def base_prompt(side: dict[str, Any]) -> str:
        path = (REPO_ROOT / side["prompt_file"]).resolve() if side.get("prompt_file") else PROMPT_FILE
        if not path.is_file():
            raise FileNotFoundError(f"{side['faction']} points to a missing prompt_file: {path}")
        return path.read_text(encoding="utf-8").rstrip("\n") + "\n"

    if m.get("team_goal") == "allies_defend":
        if m.get("rival_goal"):
            raise ValueError("use either rival_goal or team_goal, not both")
        prompt_dir = out_dir / "prompts"
        prompt_dir.mkdir(parents=True, exist_ok=True)
        template = m.get("goal_text") or ALLY_DEFEND_GOAL
        for me, ally in ((sides[0], sides[1]), (sides[1], sides[0])):
            path = prompt_dir / f"{me['faction']}.txt"
            extra = (me.get("extra_prompt") or "").strip()
            path.write_text(
                base_prompt(me)
                + template.format(
                    ally_name=ally.get("name") or ally["faction"],
                    ally_key=ally["faction"],
                    goal_turns=GOAL_TURNS,
                )
                + (f"- {extra}\n" if extra else ""),
                encoding="utf-8",
            )
            PROMPT_BY_FACTION[me["faction"]] = path
    elif m.get("rival_goal"):
        prompt_dir = out_dir / "prompts"
        prompt_dir.mkdir(parents=True, exist_ok=True)
        for me, rival in ((sides[0], sides[1]), (sides[1], sides[0])):
            path = prompt_dir / f"{me['faction']}.txt"
            template = RIVAL_GOAL_AGGRESSIVE if m.get("rival_goal") == "aggressive" else RIVAL_GOAL
            extra = (me.get("extra_prompt") or "").strip()
            path.write_text(
                base_prompt(me)
                + template.format(
                    rival_name=rival.get("name") or rival["faction"],
                    rival_key=rival["faction"],
                )
                + (f"- {extra}\n" if extra else ""),
                encoding="utf-8",
            )
            PROMPT_BY_FACTION[me["faction"]] = path
    elif any(side.get("prompt_file") or (side.get("extra_prompt") or "").strip() for side in sides):
        prompt_dir = out_dir / "prompts"
        prompt_dir.mkdir(parents=True, exist_ok=True)
        for me in sides:
            path = prompt_dir / f"{me['faction']}.txt"
            extra = (me.get("extra_prompt") or "").strip()
            path.write_text(base_prompt(me) + (f"\n- {extra}\n" if extra else ""), encoding="utf-8")
            PROMPT_BY_FACTION[me["faction"]] = path


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _ownership_colour_score(path: Path) -> float:
    """Share of strategic map pixels that are coloured faction territory (vs blank parchment/sea)."""
    raw = subprocess.run(
        [
            obs_mod.find_ffmpeg(), "-v", "error", "-i", str(path),
            "-vf", "crop=1700:1000:350:150,scale=170:100",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        capture_output=True, check=False,
    ).stdout
    n = len(raw) // 3
    if n == 0:
        return 0.0
    off = 0
    for i in range(n):
        h, sat, val = colorsys.rgb_to_hsv(raw[3 * i] / 255, raw[3 * i + 1] / 255, raw[3 * i + 2] / 255)
        if (sat > 0.18 and not (0.06 <= h <= 0.15)) or (sat < 0.12 and val > 0.6):
            off += 1
    return off / n


def _keep_display_on() -> None:
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)


def _frame_is_black(path: Path) -> bool:
    try:
        return path.stat().st_size < 200_000
    except OSError:
        return True


def _save_frame(obs: obs_mod.OBSWebSocketClient, path: Path) -> bool:
    for attempt in range(3):
        obs.save_screenshot(path)
        time.sleep(0.3)
        if not _frame_is_black(path):
            return True
        print(f"[OBS] {path.name} came out black (attempt {attempt + 1}); retrying", flush=True)
        _keep_display_on()
        time.sleep(2.0)
    return False


def _use_window_capture_scene(obs: obs_mod.OBSWebSocketClient) -> str | None:
    """Create/update the dedicated ROME II window capture scene in OBS without touching user or ATTILA scenes."""
    previous = obs.call("GetCurrentProgramScene").get("currentProgramSceneName")
    scenes = [sc.get("sceneName") for sc in obs.call("GetSceneList").get("scenes", [])]
    if CAPTURE_SCENE not in scenes:
        obs.call("CreateScene", {"sceneName": CAPTURE_SCENE})
    inputs = [i.get("inputName") for i in obs.call("GetInputList").get("inputs", [])]
    if CAPTURE_INPUT not in inputs:
        obs.call(
            "CreateInput",
            {
                "sceneName": CAPTURE_SCENE,
                "inputName": CAPTURE_INPUT,
                "inputKind": "window_capture",
                "inputSettings": {"method": 2, "cursor": False, "client_area": True, "priority": 2},
            },
        )
        time.sleep(1.0)
    items = obs.call("GetInputPropertiesListPropertyItems", {"inputName": CAPTURE_INPUT, "propertyName": "window"})[
        "propertyItems"
    ]
    target = next((i for i in items if str(i.get("itemValue", "")).lower().endswith(":rome2.exe")), None)
    if target is None:
        raise RuntimeError(f"ROME II window not offered by OBS window capture: {[i.get('itemName') for i in items]}")
    obs.call(
        "SetInputSettings",
        {
            "inputName": CAPTURE_INPUT,
            "inputSettings": {
                "window": target["itemValue"],
                "method": 2,
                "cursor": False,
                "client_area": True,
                "priority": 2,
            },
            "overlay": True,
        },
    )
    item_id = obs.call("GetSceneItemId", {"sceneName": CAPTURE_SCENE, "sourceName": CAPTURE_INPUT})["sceneItemId"]
    vs = obs.call("GetVideoSettings")
    obs.call(
        "SetSceneItemTransform",
        {
            "sceneName": CAPTURE_SCENE,
            "sceneItemId": item_id,
            "sceneItemTransform": {
                "boundsType": "OBS_BOUNDS_SCALE_INNER",
                "boundsWidth": float(vs["baseWidth"]),
                "boundsHeight": float(vs["baseHeight"]),
                "positionX": 0.0,
                "positionY": 0.0,
                "alignment": 5,
                "boundsAlignment": 0,
            },
        },
    )
    obs.call("SetCurrentProgramScene", {"sceneName": CAPTURE_SCENE})
    time.sleep(2.0)
    print(f"[OBS] ROME II window capture scene active ({target.get('itemName')}); previous scene {previous!r}", flush=True)
    return previous


def _command_was_overwritten(cmd_id: str) -> bool:
    cmd_path = app_paths.state_writer_dir() / "command.json"
    if (cmd_path.parent / "results" / f"{cmd_id}.json").exists():
        return False
    try:
        on_disk = json.loads(cmd_path.read_text(encoding="utf-8")).get("command_id")
    except (OSError, ValueError):
        return False
    return bool(on_disk) and on_disk != cmd_id


def _send_immediate(actions: list[dict[str, Any]], label: str, log: list[dict[str, Any]], timeout: float = 30.0) -> dict[str, Any]:
    cmd_path = app_paths.state_writer_dir() / "command.json"
    res_path = app_paths.state_writer_dir() / "result.json"
    for attempt in range(2):
        cmd = sw.build_command(actions, turn_phase="immediate", skip_before=True, lite_snap=True)
        sw.write_command(cmd, command_path=cmd_path)
        try:
            res = sw.wait_for_result(cmd["command_id"], result_path=res_path, timeout_s=timeout)
            break
        except TimeoutError:
            if attempt == 0 and _command_was_overwritten(cmd["command_id"]):
                print(f"[writer:{label}] command overwritten before pickup; resending", flush=True)
                continue
            raise
    summary = [(r.get("type"), r.get("ok"), r.get("message")) for r in (res.get("actions") or [])]
    print(f"[writer:{label}] status={res.get('status')} results={summary}", flush=True)
    log.append({"label": label, "status": res.get("status"), "actions": res.get("actions")})
    return res


def _read_state_snapshot(timeout_s: float = 60.0) -> dict[str, Any]:
    rt_mod.refresh_live_state(timeout=timeout_s)
    return json.loads((app_paths.state_reader_dir() / "state.json").read_text(encoding="utf-8"))


def _faction_entry(state: dict[str, Any] | None, fkey: str) -> dict[str, Any]:
    for fac in (state or {}).get("factions") or []:
        if isinstance(fac, dict) and (fac.get("key") or fac.get("faction_key")) == fkey:
            return fac
    return {}


def _enforce_observer_peace(observer: str, log: list[dict[str, Any]], state: dict[str, Any] | None = None) -> None:
    wars = [str(k) for k in (_faction_entry(state, observer).get("at_war_with") or [])]
    if wars:
        _send_immediate(
            [{"type": "force_make_peace", "faction_key": observer, "target_faction_key": k} for k in wars],
            "observer_peace",
            log,
            timeout=30.0,
        )
    _send_immediate(
        [{
            "type": "force_diplomacy",
            "faction_key": observer,
            "target_faction_key": "all",
            "diplomacy": "war",
            "can_offer": False,
            "can_accept": False,
            "bidirectional": True,
        }],
        "observer_lock",
        log,
        timeout=20.0,
    )


def _peace_keeper(observer: str, enemies: set[str], done: threading.Event, every_s: float, log: list[dict[str, Any]]) -> None:
    cmd_path = app_paths.state_writer_dir() / "command.json"
    res_path = app_paths.state_writer_dir() / "result.json"
    while not done.wait(every_s):
        for enemy in sorted(enemies):
            if done.is_set():
                return
            try:
                cmd = sw.build_command(
                    [{"type": "force_make_peace", "faction_key": observer, "target_faction_key": enemy}],
                    turn_phase="immediate", skip_before=True, lite_snap=True,
                )
                sw.write_command(cmd, command_path=cmd_path)
                res = sw.wait_for_result(cmd["command_id"], result_path=res_path, timeout_s=20.0)
            except Exception as exc:
                log.append({"label": "peace_keeper", "enemy": enemy, "error": repr(exc)[:200]})
                continue
            acts = res.get("actions") or []
            if any(a.get("ok") for a in acts):
                print(f"[peace_keeper] {observer} -> {enemy}: peace forced again", flush=True)
                log.append({"label": "peace_keeper", "enemy": enemy, "status": res.get("status"), "actions": acts})


def _enforce_duel(observer: str, log: list[dict[str, Any]], state: dict[str, Any] | None) -> None:
    """Duel mode (ISOLATE_SIDES): only SIDE_A and SIDE_B fight each other."""
    actions: list[dict[str, Any]] = []
    for me, rival in ((SIDE_A, SIDE_B), (SIDE_B, SIDE_A)):
        fac = _faction_entry(state, me)
        for k in fac.get("at_war_with") or []:
            if k != rival:
                actions.append({"type": "force_make_peace", "faction_key": me, "target_faction_key": str(k)})
        for k in fac.get("allied_with") or []:
            for t in ("force_break_alliance", "force_break_defensive_alliance", "force_break_military_alliance"):
                actions.append({"type": t, "faction_key": me, "target_faction_key": str(k)})
        if state is not None and rival not in (fac.get("at_war_with") or []):
            actions.append({"type": "force_declare_war", "faction_key": me, "target_faction_key": rival})
    if actions:
        _send_immediate(actions, "duel_cleanup", log, timeout=40.0)
    locks = []
    for me in (SIDE_A, SIDE_B):
        locks.append({
            "type": "force_diplomacy", "faction_key": me, "target_faction_key": "all", "diplomacy": "war",
            "can_offer": False, "can_accept": False, "bidirectional": True,
        })
    for dip in ("peace", "non aggression pact", "alliance", "defensive alliance", "military alliance"):
        locks.append({
            "type": "force_diplomacy", "faction_key": SIDE_A, "target_faction_key": SIDE_B, "diplomacy": dip,
            "can_offer": False, "can_accept": False, "bidirectional": True,
        })
    _send_immediate(locks, "duel_lock", log, timeout=40.0)


def _enforce_allies(log: list[dict[str, Any]], state: dict[str, Any] | None) -> None:
    """Partner mode (ALLY_LOCK): SIDE_A and SIDE_B never fight each other."""
    actions: list[dict[str, Any]] = []
    fac_a = _faction_entry(state, SIDE_A)
    if SIDE_B in (fac_a.get("at_war_with") or []):
        actions.append({"type": "force_make_peace", "faction_key": SIDE_A, "target_faction_key": SIDE_B})
    if state is not None and SIDE_B not in (fac_a.get("trading_with") or []):
        actions.append({"type": "force_make_trade_agreement", "faction_key": SIDE_A, "target_faction_key": SIDE_B})
    actions.append({
        "type": "force_diplomacy", "faction_key": SIDE_A, "target_faction_key": SIDE_B, "diplomacy": "war",
        "can_offer": False, "can_accept": False, "bidirectional": True,
    })
    _send_immediate(actions, "ally_lock", log, timeout=40.0)


# Opened by a click on the map or by the resting cursor. They have no close button, so they are only hidden;
# the observer is scripted and does not need them.
HIDE_FOR_PICTURE = ("settlement_panel", "units_panel", "Tooltip", "layout/info_panel_holder")


def _hide_selection_panels() -> None:
    for panel in HIDE_FOR_PICTURE:
        try:
            if (ui_actions.dump(panel) or {}).get("visible"):
                bridge_client.request("ui_call", f"path={panel};method=SetVisible;a1=false")
        except Exception as exc:
            print(f"[capture] could not hide {panel}: {exc}", flush=True)


def _screen_blockers() -> list[str]:
    """Windows and lists that would cover the picture."""
    tree = ui_actions.dump("", 1, 80) or {}
    covers = {"events", "diplomacy_dropdown", *ui_actions.BLOCKING_PANELS}
    kids = tree.get("kids") or []
    return [k["id"] for k in (kids.values() if isinstance(kids, dict) else kids)
            if k.get("visible") and k.get("id") in covers and ui_actions.panel_open(k["id"])]


def _clear_screen(log: list[dict[str, Any]], turn: int) -> list[str]:
    """Close everything that covers the picture. Returns what could not be closed."""
    blockers: list[str] = []
    for _ in range(3):
        _clear_observer_popups(log, turn)
        try:
            ui_actions.close_blocking_panels()
            blockers = _screen_blockers()
        except Exception as exc:
            blockers = [f"unknown: {exc}"]
        if not blockers:
            _hide_selection_panels()
            return []
        time.sleep(0.8)
    print(f"WARNING: T{turn} the picture is covered by {blockers}", flush=True)
    return blockers


def _find_rome2_hwnd() -> int:
    """The window of Rome2.exe itself. A title search also matches "Google Chrome"."""
    return int(_find_game_window() or 0)


def _post_escape() -> bool:
    """Non-activating Escape to ROME II (PostMessageW, no focus change) to skip intro flybys or event movies."""
    hwnd = _find_rome2_hwnd()
    if not hwnd:
        return False
    user32 = ctypes.windll.user32
    user32.PostMessageW(hwnd, 0x0100, 0x1B, 0)
    time.sleep(0.08)
    user32.PostMessageW(hwnd, 0x0101, 0x1B, 0)
    return True


def _map_is_open() -> bool:
    node = ui_actions.dump("campaign_tactical_map", depth=0)
    return bool(node and node.get("visible"))


def _open_map() -> bool:
    if _map_is_open():
        return True
    for _ in range(3):
        try:
            ui_actions.click(MAP_TOGGLE_HUD)
        except Exception:
            pass
        time.sleep(1.5)
        if _map_is_open():
            return True
    return False


def _close_map() -> bool:
    if not _map_is_open():
        return True
    for _ in range(3):
        for path in (MAP_TOGGLE_OPEN, MAP_TOGGLE_HUD):
            try:
                ui_actions.click(path)
                break
            except Exception:
                continue
        time.sleep(1.2)
        if not _map_is_open():
            return True
    return False


def _capture_strategic_map(
    obs: obs_mod.OBSWebSocketClient,
    turn: int,
    frames_dir: Path,
    log: list[dict[str, Any]],
) -> dict[str, Any]:
    popups = [f"covered:{b}" for b in _clear_screen(log, turn)]
    _send_immediate(
        [
            {"type": "reveal_shroud", "show_shroud": False},
            {"type": "set_camera", "region_key": CENTER_REGION, "instant": True},
        ],
        f"prep_turn_{turn}",
        log,
    )
    time.sleep(0.8)
    opened = _open_map()
    if not opened:
        popups += _clear_observer_popups(log, turn)
        opened = _open_map()
    for esc in range(4):
        if opened:
            break
        sent = _post_escape()
        popups.append(f"escape_{esc}:{'sent' if sent else 'no_window'}")
        print(f"[capture] T{turn} map blocked (intro flyby/movie); sent Escape #{esc + 1}", flush=True)
        time.sleep(2.0)
        popups += _clear_observer_popups(log, turn)
        opened = _open_map()

    filter_ok = False
    if opened:
        try:
            btn = ui_actions.dump(MAP_OWNER_BTN, depth=0)
            if btn and btn.get("state") != "selected":
                ui_actions.click(MAP_OWNER_BTN)
                time.sleep(1.0)
            filter_ok = True
        except Exception as exc:
            print(f"[capture] owner filter click note: {exc}", flush=True)

    time.sleep(1.0)
    _hide_selection_panels()  # the map itself shows a tooltip for the region under the resting cursor
    shot = frames_dir / f"turn_{turn:03d}.png"
    frame_ok = _save_frame(obs, shot) and opened
    score = _ownership_colour_score(shot) if frame_ok else 0.0
    repaints = 0
    while frame_ok and score < COLOUR_SCORE_MIN and repaints < 2:
        repaints += 1
        try:
            ui_actions.click(MAP_DIPLO_BTN)
            time.sleep(0.6)
            ui_actions.click(MAP_OWNER_BTN)
            time.sleep(1.2)
        except Exception:
            break
        frame_ok = _save_frame(obs, shot) and opened
        score = _ownership_colour_score(shot) if frame_ok else 0.0

    print(
        f"[OBS] Strategic Map screenshot: {shot.name} "
        f"(frame_ok={frame_ok}, colour_score={score:.3f}, repaints={repaints}, map_open={opened})",
        flush=True,
    )
    closed = _close_map()
    health = _send_immediate([{"type": "set_camera", "get_only": True}], f"bridge_health_{turn}", log, timeout=45.0)
    h0 = (health.get("actions") or [{}])[0]
    return {
        "turn": turn,
        "frame": shot.name,
        "popups": popups,
        "frame_ok": frame_ok and score >= COLOUR_SCORE_MIN,
        "colour_score": round(score, 4),
        "repaints": repaints,
        "map_open": opened,
        "filter_ok": filter_ok,
        "map_closed_after": closed,
        "bridge_ok_after_map": h0.get("ok"),
    }


def _stop_recording(obs: obs_mod.OBSWebSocketClient) -> str | None:
    """Stop OBS if it records. A forgotten recording fills about 100 GB per hour."""
    if not obs.call("GetRecordStatus").get("outputActive"):
        return None
    return obs.call("StopRecord").get("outputPath")


def _record_pan(
    obs: obs_mod.OBSWebSocketClient,
    turn: int,
    waypoints: list[str],
    log: list[dict[str, Any]],
    camera: dict[str, Any] | None = None,
    name: str = "",
    duration_s: float | None = None,
) -> Path | None:
    """Record one smooth 3D camera pan through `waypoints` via OBS, re-encode, and delete the raw OBS file.
    One place alone gives a still shot."""
    # A flight to the spot the camera is already on freezes the game's scripts (live, 31 Dec 2026).
    still = len(set(waypoints)) < 2
    cam_in = {**PAN_CAMERA, **(camera or {})}
    zoom = float(cam_in.get("zoom", cam_in.get("d", 0.65)))
    cam = {"d": float(cam_in.get("d", zoom)), "b": float(cam_in.get("b", 0.0)), "h": float(cam_in.get("h", 0.5))}
    dur = float(duration_s or cam_in.get("duration") or PAN_DURATION_S)
    tag = f"{turn:03d}_{name}" if name else f"{turn:03d}"

    _close_map()
    _clear_screen(log, turn)
    _send_immediate(
        [
            {"type": "reveal_shroud", "show_shroud": False},
            {"type": "set_camera", "region_key": waypoints[0], "instant": True, "zoom": zoom},
        ],
        f"pan_start_{tag}",
        log,
    )
    time.sleep(1.5)
    _stop_recording(obs)
    obs.call("StartRecord")
    rec_path = None
    try:
        time.sleep(0.5)
        if not still:
            _send_immediate(
                [{"type": "set_camera", "region_waypoints": waypoints, "duration": dur, **cam}],
                f"pan_{tag}",
                log,
            )
        time.sleep(dur + 1.5)
    finally:
        rec_path = _stop_recording(obs)
    time.sleep(1.5)
    if not (rec_path and Path(rec_path).exists()):
        print(f"WARNING: OBS recording path missing: {rec_path!r}", flush=True)
        return None
    dst = OUT_DIR / f"pan_turn_{tag}.mp4"
    enc = subprocess.run(
        [
            obs_mod.find_ffmpeg(), "-v", "error", "-y", "-i", rec_path,
            "-c:v", "libx264", "-preset", "medium", "-crf", "21",
            "-pix_fmt", "yuv420p", "-an", str(dst),
        ],
        check=False,
    )
    if enc.returncode == 0 and dst.exists():
        Path(rec_path).unlink(missing_ok=True)
        print(f"Pan video -> {dst} ({dst.stat().st_size / 1e6:.1f} MB, raw OBS file removed)", flush=True)
    else:
        shutil.copy2(rec_path, dst)
        print(f"Pan video (raw copy, re-encode failed) -> {dst}", flush=True)
    return dst


def _battle_shots(turn: int, block: int = 5, limit: int = 8) -> list[dict[str, Any]]:
    """Shots of where the AIs fought in the last `block` turns: captured cities first, then sieges and attacks.
    Quiet blocks are filled up with cities on the border of two AIs, other ones each time."""
    try:
        snaps = {}
        for t in range(turn - block, turn + 1):
            path = OUT_DIR / "snapshots" / f"turn_{t:03d}.json"
            if path.is_file():
                snaps[t] = {r["key"]: r for r in json.loads(path.read_text(encoding="utf-8")).get("regions") or []}
        now = snaps[turn]
        score: dict[str, float] = {}

        def add(key: Any, attacker: Any, defender: Any, points: float) -> None:
            ais = (attacker in SIDES) + (defender in SIDES)
            if key in now and ais and attacker != defender:
                score[key] = score.get(key, 0.0) + points * ais

        turns = sorted(snaps)
        for a, b in zip(turns, turns[1:]):
            for key, reg in snaps[b].items():
                before = (snaps[a].get(key) or {}).get("owner")
                if before != reg.get("owner"):
                    add(key, reg.get("owner"), before, 3.0)
        log_path = OUT_DIR / "turn_logs.jsonl"
        for line in log_path.read_text(encoding="utf-8").splitlines() if log_path.is_file() else []:
            row = json.loads(line)
            if turn - block <= int(row.get("turn") or 0) < turn:
                for c in row.get("combat_updates") or []:
                    add(c.get("target_region"), row.get("faction_key"), c.get("owner_before"), 4.0 if c.get("besieging") else 1.0)

        def dist(a: str, b: str) -> float:
            return ((now[a]["x"] - now[b]["x"]) ** 2 + (now[a]["y"] - now[b]["y"]) ** 2) ** 0.5

        groups: list[list[str]] = []
        used: set[str] = set()
        for key in sorted(score, key=lambda k: (-score[k], k)):
            if score[key] <= 2.0 and len(groups) >= 5:  # an attack that has not arrived: nothing to see yet
                break
            if key not in used and len(groups) < limit:
                near = [k for k in score if k != key and k not in used and dist(k, key) <= 60]
                group = [key, *sorted(near, key=lambda k: dist(k, key))[:2]]
                used.update(group)
                groups.append(group)
        border = sorted(
            k for k, reg in now.items() if k not in used and reg.get("owner") in SIDES
            and any((now.get(n) or {}).get("owner") in SIDES and now[n]["owner"] != reg["owner"]
                    for n in reg.get("adjacent") or [])
        )
        start = turn // block * 3
        for i in range(len(border)):
            key = border[(start + i) % len(border)]
            if len(groups) < 5 and all(dist(key, k) > 60 for g in groups for k in g):
                groups.append([key])
        shots = []
        for group in groups:
            if len(group) == 1:  # a pan needs two places
                near = [n for n in now[group[0]].get("adjacent") or [] if n in now and n != group[0]]
                near = near or [n for n in now if n != group[0]]  # an island has no land neighbour
                group = [min(near, key=lambda k: dist(k, group[0])), group[0]]
                name = group[1]
            else:
                name = group[0]
                group = sorted(group, key=lambda k: (now[k]["x"], now[k]["y"]))
            shots.append({"name": "battle_" + name.removeprefix("emp_"), "waypoints": group, "duration": 8.0,
                          "camera": {"zoom": 0.85, "d": 0.85, "b": 0.0, "h": 0.5}})
        return shots
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print(f"[pan] could not choose the battle shots: {exc!r}", flush=True)
        return []


def _event_spots(turn: int) -> list[tuple[str, str]]:
    """Cities the AIs captured (`taken`) or began to besiege (`siege`) in the turn just played."""
    before, now = (
        {r["key"]: r.get("owner") for r in json.loads(
            (OUT_DIR / "snapshots" / f"turn_{t:03d}.json").read_text(encoding="utf-8")).get("regions") or []}
        for t in (turn - 1, turn)
    )
    taken = [k for k, o in now.items() if o != before.get(k) and (o in SIDES or before.get(k) in SIDES)]
    taken.sort(key=lambda k: -((now[k] in SIDES) + (before.get(k) in SIDES)))
    siege: list[str] = []
    for line in (OUT_DIR / "turn_logs.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("turn") == turn - 1:
            for c in row.get("combat_updates") or []:
                key = c.get("target_region")
                if c.get("besieging") and key in now and key not in taken and key not in siege:
                    siege.append(key)
    return [(k, "taken") for k in taken] + [(k, "siege") for k in siege]


def _record_event_clips(
    obs: obs_mod.OBSWebSocketClient, turn: int, log: list[dict[str, Any]], filmed: dict[str, int], limit: int = 4,
) -> None:
    """Short still shots of this turn's events. A siege that goes on is filmed again after 3 turns."""
    try:
        spots = [(k, what) for k, what in _event_spots(turn) if what == "taken" or turn - filmed.get(k, -9) >= 3]
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print(f"[clip] no event clips for turn {turn}: {exc!r}", flush=True)
        return
    for key, what in spots[:limit]:
        try:
            _record_pan(obs, turn, [key], log, {"zoom": 1.0}, name=f"clip_{what}_{key.removeprefix('emp_')}", duration_s=4.0)
            filmed[key] = turn
        except Exception as exc:
            print(f"[ERROR] clip {key} failed: {exc!r}", flush=True)


def _record_block_pans(
    obs: obs_mod.OBSWebSocketClient,
    turn: int,
    ctl: dict[str, Any],
    log: list[dict[str, Any]],
) -> list[Path]:
    """Record `pan_shots` of control.json if set, else where the AIs fought, else the match's own shots."""
    shots = ctl.get("pan_shots") or _battle_shots(turn) or PAN_SHOTS
    out: list[Path] = []
    if shots:
        for idx, shot in enumerate(shots):
            wps = list(shot.get("waypoints") or PAN_WAYPOINTS)
            name = str(shot.get("name") or f"shot{idx + 1}").strip()
            try:
                p = _record_pan(obs, turn, wps, log, camera=shot.get("camera"), name=name, duration_s=shot.get("duration"))
            except Exception as exc:  # the other shots are still wanted
                print(f"[ERROR] pan {name} failed: {exc!r}", flush=True)
                continue
            if p:
                out.append(p)
    else:
        wps = list(ctl.get("pan_waypoints") or PAN_WAYPOINTS)
        p = _record_pan(obs, turn, wps, log, camera=ctl.get("pan_camera"))
        if p:
            out.append(p)
    return out


def _run_filter_diag(obs: obs_mod.OBSWebSocketClient, log: list[dict[str, Any]]) -> dict[str, Any]:
    """Test mode (`--diag-filter`): verify one Strategic Map capture and one 3D camera pan, no LLM calls."""
    global OUT_DIR
    diag_dir = OUT_DIR / "diag"
    diag_dir.mkdir(parents=True, exist_ok=True)
    cap = _capture_strategic_map(obs, 901, diag_dir, log)
    print("[diag] capture 901:", cap, flush=True)
    keep = OUT_DIR
    OUT_DIR = diag_dir
    try:
        pan = _record_pan(obs, 902, PAN_WAYPOINTS, log, duration_s=min(PAN_DURATION_S, 8.0))
        print("[diag] pan 902:", pan, flush=True)
    finally:
        OUT_DIR = keep
    return {"capture": cap, "pan": str(pan) if pan else None}


def _read_control(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_status(path: Path, **fields: Any) -> None:
    fields["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    path.write_text(json.dumps(fields, indent=2, default=str), encoding="utf-8")


def _connect_obs(tries: int = 25) -> tuple[obs_mod.OBSWebSocketClient, dict[str, Any]]:
    cfg = obs_mod.load_obs_ws_config()
    for attempt in range(tries):
        client = obs_mod.OBSWebSocketClient(
            host="127.0.0.1", port=int(cfg.get("server_port", 4455)), password=str(cfg.get("server_password", "")),
        )
        try:
            client.connect()
            return client, client.call("GetVersion")
        except (OSError, RuntimeError):  # 207: OBS is still starting
            try:
                client.close()
            except Exception:
                pass
            if attempt == tries - 1:
                raise
            time.sleep(1.0)
    raise RuntimeError("OBS did not answer")


def _probe_agent(settings: config.AISettings) -> tuple[bool, str]:
    try:
        if settings.agent == "codex":
            from ai_agent.codex_agent.client import CodexSession
            with CodexSession(model=settings.model, reasoning_effort=settings.thinking, timeout=120.0) as sess:
                reply = sess.ask("Reply with the single word OK.")
        elif settings.agent == "agy":
            from ai_agent.agy_agent.client import AgySession
            with AgySession(model=settings.model, thinking=settings.thinking, timeout=120.0) as sess:
                reply = sess.ask("Reply with the single word OK.")
        elif settings.agent == "claude":
            from ai_agent.claude_agent.client import ClaudeSession
            with ClaudeSession(model=settings.model, thinking=settings.thinking, timeout=120.0) as sess:
                reply = sess.ask("Reply with the single word OK.")
        elif settings.agent == "player2":
            from ai_agent.player2_agent.client import Player2Session
            with Player2Session(model=settings.model, timeout=120.0) as sess:
                reply = sess.ask("Reply with the single word OK.")
        else:
            return False, f"no probe for agent {settings.agent}"
    except Exception as exc:
        return False, repr(exc)[:300]
    return ("ok" in str(reply).lower()), str(reply)[:120]


def _prune_checkpoints(ckpt_dir: Path, keep_last: int = 3, keep_every: int = 5) -> None:
    files = sorted(ckpt_dir.glob("autosave_after_turn_*.save"))
    for f in files[:-keep_last]:
        try:
            t = int(f.stem.rsplit("_", 1)[1])
        except ValueError:
            continue
        if t % keep_every != 1:
            f.unlink(missing_ok=True)


def _save_own_turn(autosave: Path, ckpt_dir: Path, turn: int) -> None:
    """Save inside the observer's own turn: resuming from it plays nothing twice. A failure only costs the checkpoint."""
    before = autosave.stat().st_mtime_ns if autosave.exists() else 0
    try:
        bridge_client.request("cmd", "name=autosave")
        for _ in range(40):
            time.sleep(0.25)
            if autosave.exists() and autosave.stat().st_mtime_ns != before:
                time.sleep(1.5)  # let the game finish writing
                shutil.copy2(autosave, ckpt_dir / f"own_turn_{turn:03d}.save")
                print(f"[checkpoint] own_turn_{turn:03d}.save", flush=True)
                break
        else:
            print(f"[checkpoint] WARNING: no own-turn save for turn {turn}", flush=True)
    except Exception as exc:
        print(f"[checkpoint] WARNING: no own-turn save for turn {turn}: {exc!r}", flush=True)
    for old in sorted(ckpt_dir.glob("own_turn_*.save"))[:-6]:
        if _own_turn(old) % 5 != 1:  # keep the review stops 6, 11, 16, ...
            old.unlink(missing_ok=True)


def _checkpoint_turn(path: Path) -> int:
    m = re.fullmatch(r"autosave_after_turn_(\d+)", path.stem)
    return int(m.group(1)) if m else 0


def _own_turn(path: Path) -> int:
    """own_turn_N.save was made during the observer's own turn N (`cmd autosave`): nothing is played again."""
    m = re.fullmatch(r"own_turn_(\d+)", path.stem)
    return int(m.group(1)) if m else 0


def _rewind_records(out_dir: Path, first_turn: int) -> None:
    """Put memory back to the start of `first_turn` and drop records of the turns that are played again."""
    saved = out_dir / "checkpoints" / f"memory_turn_{first_turn:03d}"
    if saved.is_dir():
        shutil.rmtree(out_dir / "memory", ignore_errors=True)
        shutil.copytree(saved, out_dir / "memory")
        print(f"[resume] faction memory rewound to turn {first_turn}", flush=True)
    else:
        print(f"[resume] WARNING: no saved memory for turn {first_turn}; keeping the later one", flush=True)
    for name in ("turn_reports.jsonl", "turn_logs.jsonl", "turn-audit.jsonl"):
        path = out_dir / name
        if not path.is_file():
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        keep = [ln for ln in lines if ln.strip() and int(json.loads(ln).get("turn") or 0) < first_turn]
        if len(keep) != len(lines):
            shutil.copy2(path, path.with_suffix(f".before_resume_{time.strftime('%H%M%S')}.jsonl"))
            path.write_text("".join(ln + "\n" for ln in keep), encoding="utf-8")


def _close_rome2() -> None:
    if not rome2_paths.is_rome2_running():
        return
    subprocess.run(["taskkill", "/F", "/IM", "Rome2.exe"], capture_output=True)
    deadline = time.monotonic() + 60  # the user's saves can only be restored once the game is gone
    while rome2_paths.is_rome2_running() and time.monotonic() < deadline:
        time.sleep(0.5)
    time.sleep(2.0)


def main() -> int:
    global OUT_DIR
    parser = argparse.ArgumentParser(description="Filmed LLM campaign match runner for Total War: ROME II.")
    parser.add_argument("--match", required=True, help="Match JSON (video/matches/<name>.json).")
    parser.add_argument("--label", default="", help="Output folder name under video/ (defaults to match stem).")
    parser.add_argument("--turns", type=int, default=5, help="Total End Turns to play.")
    parser.add_argument("--block", type=int, default=5, help="Turns per block; pan + review gate after each block.")
    parser.add_argument("--target-turn", type=int, default=0, help="Absolute campaign turn to stop at (overrides --turns).")
    parser.add_argument("--resume-checkpoint", default="", help="Checkpoint .save to load instead of base_save.")
    parser.add_argument("--clip", action="append", default=[], metavar="NAME:REGION[,REGION]",
                        help="Only load the checkpoint, record these shots and quit; no AI is started. Use an own --label.")
    parser.add_argument("--review-first", action="store_true",
                        help="Wait for review before the first turn, e.g. to record pans again after a resume.")
    parser.add_argument("--export-final-save", default="", help="Copy the last checkpoint to save_games under this name.")
    parser.add_argument("--diag-filter", action="store_true", help="Check Strategic Map capture + one pan, then exit (no LLM calls).")
    args = parser.parse_args()
    if args.clip and not args.label:
        parser.error("--clip needs its own --label: a clip under the match's name would cut that match's records")

    match_path = Path(args.match).resolve()
    OUT_DIR = REPO_ROOT / "video" / (args.label or match_path.stem)
    _apply_match(match_path, OUT_DIR)
    print(
        f"Match: {' vs '.join(f'{fk}={AI_MAP[fk]}' for fk in SIDES)} "
        f"base_save={BASE_SAVE} mods={MODS_SPEC} imperial={IMPERIAL_MODE} plan_ahead={PLAN_AHEAD} "
        f"front_agents={config.FRONT_AGENT_MODE} strategist={config.STRATEGIC_THINKING} treaties={'interest' if config.TREATY_INTEREST_FACTIONS else 'attitude'} "
        f"prompts={ {fk: PROMPT_BY_FACTION.get(fk, PROMPT_FILE).name for fk in SIDES} }",
        flush=True,
    )

    if rome2_paths.is_rome2_running():
        raise RuntimeError("Rome2.exe is already running; refusing to touch an existing game session.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    frames_dir = OUT_DIR / "strategic_frames"
    memory_dir = OUT_DIR / "memory"
    chat_dir = OUT_DIR / "chat"
    snap_dir = OUT_DIR / "snapshots"
    ckpt_dir = OUT_DIR / "checkpoints"
    for d in (frames_dir, memory_dir, chat_dir, snap_dir, ckpt_dir):
        d.mkdir(parents=True, exist_ok=True)

    game_root = rome2_paths.detect_game_root()
    if not game_root:
        raise RuntimeError("Total War: ROME II install not found.")
    saves_dir = rome2_paths.save_dir()

    # Install bridge with match's mods (vanilla, launcher, or list of packs)
    print(f"[bridge] Installing ROME II bridge (mods={MODS_SPEC})...", flush=True)
    from bridge import mods as bridge_mods
    if MODS_SPEC == "vanilla" or not MODS_SPEC:
        mod_packs = []
    elif MODS_SPEC == "launcher":
        mod_packs = bridge_mods.launcher_packs()
    elif isinstance(MODS_SPEC, list):
        mod_packs = [game_root.parents[1] / p for p in MODS_SPEC]  # relative to steamapps, or absolute
    else:
        mod_packs = [Path(str(MODS_SPEC))]
    bridge_install.install(game_root, packs=mod_packs)

    def _load_list(name: str) -> list[dict[str, Any]]:
        if not args.resume_checkpoint:
            return []
        try:
            rows = list(json.loads((OUT_DIR / name).read_text(encoding="utf-8")))
            # The checkpoint of turn N is the autosave inside the AI round of turn N-1.
            own = _own_turn(Path(args.resume_checkpoint))
            if own:  # the map of turn N is captured again after loading
                return [r for r in rows if int(r["to"]) <= own] if rows and "to" in rows[0] else [
                    r for r in rows if int(r.get("turn") or 0) < own]
            last = _checkpoint_turn(Path(args.resume_checkpoint)) - 1
            return [r for r in rows if last < 0 or int(r.get("to") or r.get("turn") or 0) <= last]
        except (OSError, ValueError):
            return []

    writer_log: list[dict[str, Any]] = []
    capture_log: list[dict[str, Any]] = _load_list("captures.json")
    turn_reports: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    end_turns: list[dict[str, Any]] = _load_list("end_turns.json")
    obs_proc: subprocess.Popen | None = None
    obs: obs_mod.OBSWebSocketClient | None = None
    previous_scene: str | None = None
    watcher_stop = threading.Event()
    w_thread: threading.Thread | None = None
    launch_out: dict[str, Any] = {}
    resume_temp_save: Path | None = None
    own_turn = 0
    t_start = time.time()
    run_tag = time.strftime("%Y%m%d_%H%M%S")
    final_state = "crashed"  # until the run ends in a known way
    current_turn = 0

    def dump_logs() -> None:
        (OUT_DIR / f"watch_events_{run_tag}.json").write_text(json.dumps(events, indent=2, default=str), encoding="utf-8")
        (OUT_DIR / f"writer_log_{run_tag}.json").write_text(json.dumps(writer_log, indent=2, default=str), encoding="utf-8")
        (OUT_DIR / "captures.json").write_text(json.dumps(capture_log, indent=2, default=str), encoding="utf-8")
        (OUT_DIR / "end_turns.json").write_text(json.dumps(end_turns, indent=2, default=str), encoding="utf-8")

    try:
        _keep_display_on()
        obs_running = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "if (Get-Process obs64 -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"]
        ).returncode == 0
        if not obs_running:
            sentinel_dir = Path(os.environ.get("APPDATA", "")) / "obs-studio" / ".sentinel"
            if sentinel_dir.exists():
                shutil.rmtree(sentinel_dir, ignore_errors=True)
            print("Starting OBS Studio (--minimize-to-tray --disable-shutdown-check)...", flush=True)
            obs_proc = subprocess.Popen(
                [str(OBS_EXE), "--minimize-to-tray", "--disable-shutdown-check"],
                cwd=str(OBS_EXE.parent),
            )

        obs, ver = _connect_obs()
        print(f"[OBS] Connected: OBS {ver.get('obsVersion')}", flush=True)

        sw.prune_stale_results()
        sw.enable_serialized_writes(True, ack_timeout_s=12.0)
        for stale in ("command.json", "result.json", "diplomacy_request.json", "diplomacy_response.json"):
            (app_paths.state_writer_dir() / stale).unlink(missing_ok=True)

        save_to_launch = BASE_SAVE
        if args.resume_checkpoint:
            ckpt_src = Path(args.resume_checkpoint).resolve()
            if not ckpt_src.is_file():
                raise FileNotFoundError(f"Resume checkpoint missing: {ckpt_src}")
            resume_temp_save = saves_dir / f"llm_resume_{run_tag}.save"
            shutil.copy2(ckpt_src, resume_temp_save)
            save_to_launch = resume_temp_save.name
            own_turn = _own_turn(ckpt_src)
            if own_turn:
                _rewind_records(OUT_DIR, own_turn)
            elif _checkpoint_turn(ckpt_src) > 1:
                _rewind_records(OUT_DIR, _checkpoint_turn(ckpt_src) - 1)
            # The autosave resumes inside the AI round: hold that round until the watcher is armed.
            if not own_turn:
                (app_paths.state_writer_dir() / "hold_on_load.txt").write_text(
                    "\n".join([str(int(time.time()) + 900), *SIDES]), encoding="utf-8")

        print(f"Launching ROME II: save={save_to_launch}...", flush=True)
        launch_out = launch_rome2.launch_campaign(game_root, save_to_launch, wait=240.0)
        if not launch_out.get("ready"):
            raise RuntimeError(f"ROME II launch failed: {launch_out}")
        time.sleep(2.0)

        init_state = _read_state_snapshot(timeout_s=60.0)
        start_turn = int(init_state.get("turn") or 1)
        observer = str(init_state.get("player_faction") or "")
        print(f"Campaign loaded: turn={start_turn} campaign={init_state.get('campaign_name')} observer={observer}", flush=True)
        (snap_dir / f"turn_{start_turn:03d}.json").write_text(json.dumps(init_state, indent=2, default=str), encoding="utf-8")

        if args.diag_filter:
            previous_scene = _use_window_capture_scene(obs)
            res_diag = _run_filter_diag(obs, writer_log)
            (OUT_DIR / "diag_result.json").write_text(json.dumps(res_diag, indent=2), encoding="utf-8")
            return 0 if res_diag["capture"].get("frame_ok") and res_diag.get("pan") else 1

        if observer in SIDES or not observer:
            raise RuntimeError(f"Unexpected observer faction {observer!r} (must be none of {SIDES}).")
        missing = [fk for fk in SIDES if not (_faction_entry(init_state, fk).get("regions") or [])]
        if missing and not args.resume_checkpoint:
            raise RuntimeError(f"These sides hold no region in the save: {missing}")

        first_armed = threading.Event()

        def on_event(ev: dict[str, Any]) -> None:
            events.append({"t": round(time.time() - t_start, 1), **ev})
            if ev.get("event") in ("hold_armed", "ready"):
                first_armed.set()
            if ev.get("event") == "error":
                print(f"[watch error] {str(ev)[:300]}", flush=True)

        def on_audit(rec: dict[str, Any]) -> None:
            with (OUT_DIR / "turn-audit.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, default=str) + "\n")

        def on_turn(rep: dict[str, Any]) -> None:
            turn_reports.append(rep)
            line = json.dumps(rep, default=str) + "\n"
            with (OUT_DIR / "turn_reports.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(line)
            with (OUT_DIR / "turn_logs.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(line)
            hs = rep.get("held_seconds") or 0.0
            print(
                f"[LLM T{rep.get('turn')} {rep.get('faction_key')} ({hs:.1f}s)] "
                f"valid={len(rep.get('valid_orders') or [])} rejected={len(rep.get('rejected_orders') or [])} "
                f"err={(rep.get('error') or rep.get('model_error'))!r} :: {(rep.get('thought_summary') or '')[:160]}",
                flush=True,
            )

        config.PEACEFUL_OBSERVER_FACTION = observer  # the recording ends if the observer loses its last region

        def watcher() -> None:
            try:
                wt.watch_turns(
                    agent=AI_MAP[SIDE_A].agent,
                    model=AI_MAP[SIDE_A].model,
                    thinking=AI_MAP[SIDE_A].thinking,
                    faction_key=SIDE_A,
                    player_faction_key=observer,
                    prompt_file=PROMPT_BY_FACTION.get(SIDE_A, PROMPT_FILE),
                    memory_file=memory_dir / f"{SIDE_A}.json",
                    additional_factions={
                        fk: (PROMPT_BY_FACTION.get(fk, PROMPT_FILE), memory_dir / f"{fk}.json") for fk in SIDES[1:]
                    },
                    ai_settings_by_faction=AI_MAP,
                    chat_dir=chat_dir,
                    max_steps=3,
                    auto_diplomacy="decline",
                    auto_battle="autoresolve",
                    continue_on_error=True,
                    timeout=240.0,
                    imperial_mode=IMPERIAL_MODE,
                    plan_ahead=PLAN_AHEAD,
                    directed_movement=True,
                    include_faction_lore=False,
                    on_turn_fn=on_turn,
                    on_event_fn=on_event,
                    on_audit_fn=on_audit,
                    stop_event=watcher_stop,
                )
            except Exception as exc:
                print(f"[WATCHER ERROR] {exc!r}", flush=True)
                events.append({"event": "watcher_exception", "error": repr(exc)})
                first_armed.set()

        w_thread = threading.Thread(target=watcher, daemon=True)
        if args.clip:
            first_armed.set()
        else:
            w_thread.start()
        if not first_armed.wait(timeout=120.0):
            print("WARNING: no hold_armed event within 120s; continuing", flush=True)
        time.sleep(2.0)

        if args.resume_checkpoint and own_turn:
            print(f"[resume] loaded in the observer's own turn {start_turn}", flush=True)
        elif args.resume_checkpoint:
            wait_until = time.monotonic() + 900.0
            while time.monotonic() < wait_until:
                _clear_observer_popups(writer_log, start_turn)
                now = _turn_status()
                # The first ticks still report the observer's turn, so wait for the next turn number.
                if now and now[1] and now[0] > start_turn:
                    break
                time.sleep(2.0)
            else:
                raise RuntimeError("The resumed AI round did not finish")
            init_state = _read_state_snapshot(timeout_s=60.0)
            start_turn = int(init_state.get("turn") or start_turn)
            (snap_dir / f"turn_{start_turn:03d}.json").write_text(json.dumps(init_state, indent=2, default=str), encoding="utf-8")
            print(f"[resume] AI round played with the models, now turn {start_turn}", flush=True)
        previous_scene = _use_window_capture_scene(obs)
        _enforce_observer_peace(observer, writer_log, init_state)
        if ISOLATE_SIDES:
            _enforce_duel(observer, writer_log, init_state)
        if ALLY_LOCK:
            _enforce_allies(writer_log, init_state)
        last_state: dict[str, Any] = init_state

        capture_log.append(_capture_strategic_map(obs, start_turn, frames_dir, writer_log))

        control_path = OUT_DIR / "control.json"
        status_path = OUT_DIR / "status.json"
        target_turn = args.target_turn or (start_turn + args.turns)
        if not control_path.exists():
            control_path.write_text(
                json.dumps(
                    {
                        "approved_until_turn": start_turn + args.block,
                        "resume_seq": 0,
                        "repan_seq": 0,
                        "stop": False,
                        "pan_waypoints": PAN_WAYPOINTS,
                        "pan_shots": [],
                        "pan_camera": PAN_CAMERA,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        elif (control := _read_control(control_path)).get("stop"):  # left from the run this one resumes
            control_path.write_text(json.dumps({**control, "stop": False}, indent=2), encoding="utf-8")
        seen_resume = int(_read_control(control_path).get("resume_seq", 0))
        seen_repan = int(_read_control(control_path).get("repan_seq", 0))

        def gate(state: str, turn: int, reason: str = "", probe: config.AISettings | None = None) -> bool:
            nonlocal seen_resume, seen_repan
            _write_status(status_path, state=state, turn=turn, reason=reason, target_turn=target_turn)
            print(f"[GATE] {state} turn={turn} reason={reason!r}", flush=True)
            next_probe = time.time()
            if probe is not None and usage_limits.is_usage_limit(reason):
                back = usage_limits.reset_time(reason, datetime.now())
                wait_s = max(0.0, (back - datetime.now()).total_seconds()) + 120 if back else 20 * 60
                next_probe = time.time() + wait_s
                print(f"[GATE] usage limit; first probe in {wait_s / 60:.0f} min", flush=True)
            while True:
                ctl = _read_control(control_path)
                if ctl.get("stop"):
                    return False
                if not rome2_paths.is_rome2_running():
                    print("[GATE] ROME II is no longer running; ending the run", flush=True)
                    return False
                if state == "waiting_review" and int(ctl.get("repan_seq", 0)) > seen_repan:
                    seen_repan = int(ctl.get("repan_seq", 0))
                    wps = list(ctl.get("pan_waypoints") or PAN_WAYPOINTS)
                    pname = str(ctl.get("pan_name") or "").strip()
                    print(f"[GATE] re-recording pan T{turn} name={pname!r} waypoints={wps} camera={ctl.get('pan_camera')}", flush=True)
                    try:
                        _record_pan(obs, turn, wps, writer_log, ctl.get("pan_camera"), name=pname)
                    except Exception as exc:
                        print(f"[ERROR] pan failed: {exc!r}", flush=True)
                    dump_logs()
                    print(f"[GATE] re-pan done T{turn}", flush=True)
                    continue
                if state == "waiting_review" and int(ctl.get("approved_until_turn", 0)) > turn:
                    break
                if state != "waiting_review" and int(ctl.get("resume_seq", 0)) > seen_resume:
                    seen_resume = int(ctl.get("resume_seq", 0))
                    break
                if probe is not None and time.time() >= next_probe:
                    ok, detail = _probe_agent(probe)
                    print(f"[GATE] probe {probe.agent}/{probe.model}: ok={ok} {detail!r}", flush=True)
                    _write_status(
                        status_path, state=state, turn=turn, reason=reason, target_turn=target_turn,
                        last_probe=detail, last_probe_ok=ok,
                    )
                    if ok:
                        print(f"[GATE] {probe.agent} answers again; resuming", flush=True)
                        break
                    next_probe = time.time() + 20 * 60
                time.sleep(3.0)
            _write_status(status_path, state="running", turn=turn, target_turn=target_turn)
            print(f"[GATE] continue from turn {turn}", flush=True)
            return True

        current_turn = start_turn
        observer_enemies: set[str] = set()
        step = 0
        consecutive_error_turns = 0
        stopped = False
        bad_frames = 0
        filmed_events: dict[str, int] = {}
        out_sides: set[str] = {fk for fk in SIDES if not (_faction_entry(last_state, fk).get("regions") or [])}

        for spec in args.clip:
            name, _, places = spec.partition(":")
            try:
                _record_pan(obs, current_turn, places.split(","), writer_log, {"zoom": 1.0}, name=name, duration_s=5.0)
            except Exception as exc:
                print(f"[ERROR] clip {name} failed: {exc!r}", flush=True)
        if args.clip:
            stopped = True
        elif args.review_first and not gate("waiting_review", current_turn, "review before the first turn"):
            stopped = True
        while current_turn < target_turn and not stopped:
            if _read_control(control_path).get("stop"):
                print(f"[CONTROL] stop requested at turn {current_turn}", flush=True)
                break
            if not w_thread.is_alive():
                final_state = "watcher_stopped"  # resume from the last checkpoint
                break
            if not rome2_paths.is_rome2_running():
                final_state = "game_closed"
                break
            step += 1
            print(f"\n=== End Turn {step} (from turn {current_turn}, target {target_turn}) ===", flush=True)
            reports_before = len(turn_reports)
            keeper_done = threading.Event()
            try:
                _enforce_observer_peace(observer, writer_log, last_state)
                if ISOLATE_SIDES:
                    _enforce_duel(observer, writer_log, last_state)
                if ALLY_LOCK:
                    _enforce_allies(writer_log, last_state)
                observer_enemies.update(str(k) for k in (_faction_entry(last_state, observer).get("at_war_with") or []))
                if OBSERVER_PEACE_EVERY_S > 0 and observer_enemies:
                    threading.Thread(
                        target=_peace_keeper, daemon=True,
                        args=(observer, observer_enemies, keeper_done, OBSERVER_PEACE_EVERY_S, writer_log),
                    ).start()
                t0 = time.time()
                res = _end_observer_turn(current_turn, writer_log, timeout_s=900.0)
                keeper_done.set()
                post = _read_state_snapshot(timeout_s=60.0)
                last_state = post
            except Exception as exc:
                keeper_done.set()
                print(f"[ERROR] End Turn step failed: {exc!r}", flush=True)
                now = _turn_status()
                if now and now[0] > current_turn:
                    print(f"[end_turn] the game is already in turn {now[0]}; reading it again", flush=True)
                elif not gate("paused", current_turn, f"end_turn exception: {exc!r}"[:300]):
                    break
                continue

            new_turn = int(post.get("turn") or current_turn)
            end_turns.append({
                "step": step, "from": current_turn, "to": new_turn,
                "status": res.get("status"), "seconds": round(time.time() - t0, 1),
            })
            print(f"End Turn {step}: status={res.get('status')} turn {current_turn}->{new_turn} in {time.time() - t0:.0f}s", flush=True)
            (snap_dir / f"turn_{new_turn:03d}.json").write_text(json.dumps(post, indent=2, default=str), encoding="utf-8")
            autosave = saves_dir / "auto_save.save"
            shutil.copytree(memory_dir, ckpt_dir / f"memory_turn_{new_turn:03d}", dirs_exist_ok=True)
            if autosave.exists():
                shutil.copy2(autosave, ckpt_dir / f"autosave_after_turn_{new_turn:03d}.save")
                _prune_checkpoints(ckpt_dir)
            dump_logs()

            if res.get("status") != "completed" or new_turn <= current_turn:
                if not gate("paused", current_turn, f"end_turn status={res.get('status')} turn {current_turn}->{new_turn}"):
                    break
                continue

            obs_regions = _faction_entry(post, observer).get("regions") or []
            obs_wars = _faction_entry(post, observer).get("at_war_with") or []
            print(f"[observer] {observer} regions={len(obs_regions)} at_war_with={obs_wars}", flush=True)
            if not obs_regions:
                if not gate("paused", new_turn, f"observer {observer} has no regions left"):
                    break
            played_turn, current_turn = current_turn, new_turn
            _save_own_turn(autosave, ckpt_dir, current_turn)
            _record_event_clips(obs, current_turn, writer_log, filmed_events)

            # Match over: at most one side still has regions. A side without any may live on in its armies.
            landless = {fk for fk in SIDES if not (_faction_entry(post, fk).get("regions") or [])}
            for fk in sorted(landless - out_sides):
                print(f"[SIDE OUT] T{current_turn}: {fk} has no regions left", flush=True)
            for fk in sorted(out_sides - landless):
                print(f"[SIDE BACK] T{current_turn}: {fk} holds a region again", flush=True)
            out_sides = landless
            if len(SIDES) - len(landless) <= 1:
                print(f"[MATCH OVER] T{current_turn}: {sorted(landless)} has no regions left", flush=True)
                try:
                    capture_log.append(_capture_strategic_map(obs, current_turn, frames_dir, writer_log))
                except Exception as exc:
                    print(f"[capture] T{current_turn} final capture failed: {exc!r}", flush=True)
                try:
                    _record_block_pans(obs, current_turn, _read_control(control_path), writer_log)
                except Exception as exc:
                    print(f"[ERROR] pan failed: {exc!r}", flush=True)
                obs_mod.main(["stitch", "--in-dir", str(frames_dir), "--out", str(OUT_DIR / "strategic_map_timelapse.mp4"), "--fps", "1.5"])
                dump_logs()
                break

            new_reports = [r for r in turn_reports[reports_before:] if r.get("turn") == played_turn]
            bad: list[str] = []
            for fk in SIDES:
                reps = [r for r in new_reports if r.get("faction_key") == fk]
                if not reps:
                    if fk in out_sides:
                        continue
                    bad.append(f"{fk}: no report for T{played_turn}")
                elif any(r.get("error") or r.get("model_error") for r in reps):
                    bad.append(f"{fk}: {str(next(r.get('error') or r.get('model_error') for r in reps if r.get('error') or r.get('model_error')))[:400]}")

            if not rome2_paths.is_rome2_running():
                final_state = "game_closed"
                break
            time.sleep(1.5)
            cap: dict[str, Any] = {}
            for cap_attempt in range(2):
                try:
                    cap = _capture_strategic_map(obs, current_turn, frames_dir, writer_log)
                except Exception as exc:
                    cap = {"turn": current_turn, "frame_ok": False, "error": repr(exc), "attempt": cap_attempt}
                    print(f"[capture] T{current_turn} attempt {cap_attempt} failed: {exc!r}", flush=True)
                    time.sleep(5.0)
                    try:
                        obs.call("GetVersion")
                    except Exception:
                        try:
                            obs, _ver = _connect_obs(tries=5)
                            _use_window_capture_scene(obs)
                            print("[OBS] reconnected", flush=True)
                        except Exception as exc2:
                            print(f"[OBS] could not reconnect: {exc2!r}", flush=True)
                    continue
                break
            capture_log.append(cap)
            dump_logs()

            if bad:
                consecutive_error_turns += 1
                failing = next((AI_MAP[fk] for fk in SIDES if any(b.startswith(fk) for b in bad)), None)
                reason = "; ".join(bad)
                stopped = not gate("paused", current_turn, f"model error: {reason}", probe=failing)
                if stopped:
                    break
            else:
                consecutive_error_turns = 0

            bad_frames = 0 if cap.get("frame_ok") else bad_frames + 1
            if bad_frames >= 3:
                if not gate("paused", current_turn, f"strategic map capture failed: {cap}"[:300]):
                    break

            if (current_turn - 1) % args.block == 0 or current_turn >= target_turn:
                ctl_now = _read_control(control_path)
                try:
                    _record_block_pans(obs, current_turn, ctl_now, writer_log)
                except Exception as exc:
                    print(f"[ERROR] pan failed: {exc!r}", flush=True)
                obs_mod.main(["stitch", "--in-dir", str(frames_dir), "--out", str(OUT_DIR / "strategic_map_timelapse.mp4"), "--fps", "1.5"])
                print(f"[BLOCK DONE] turn={current_turn} elapsed={time.time() - t_start:.0f}s", flush=True)
                if current_turn < target_turn and not gate("waiting_review", current_turn, "block finished"):
                    break

        watcher_stop.set()
        if w_thread.is_alive():
            w_thread.join(timeout=45.0)
        if args.export_final_save:
            ckpts = sorted(ckpt_dir.glob("autosave_after_turn_*.save"))
            dst_save = saves_dir / args.export_final_save
            if ckpts and not dst_save.exists():
                shutil.copy2(ckpts[-1], dst_save)
                print(f"Exported final save -> {dst_save}", flush=True)
        if final_state == "crashed":
            final_state = "finished" if current_turn >= target_turn else "stopped"
        print(f"\n=== MATCH COMPLETE in {time.time() - t_start:.0f}s (turn {current_turn}) ===", flush=True)
        return 0
    finally:
        watcher_stop.set()
        if w_thread is not None and w_thread.is_alive():
            w_thread.join(timeout=30.0)
        dump_logs()
        _write_status(OUT_DIR / "status.json", state=final_state, turn=current_turn)
        if obs is not None:
            try:
                _stop_recording(obs)
            except Exception:
                pass
            try:
                if previous_scene:
                    obs.call("SetCurrentProgramScene", {"sceneName": previous_scene})
            except Exception:
                pass
            try:
                obs.close()
            except Exception:
                pass
        _close_rome2()
        if obs_proc is not None and obs_proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(obs_proc.pid)], capture_output=True)
            try:
                obs_proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                obs_proc.kill()
            sentinel_dir = Path(os.environ.get("APPDATA", "")) / "obs-studio" / ".sentinel"
            if sentinel_dir.exists():
                shutil.rmtree(sentinel_dir, ignore_errors=True)
        bdir = launch_out.get("backup")
        if bdir:
            restored = launch_rome2.restore_user_data(Path(bdir))
            print(f"[teardown] Backup restored ({len(restored)} items) & SHA-256 verified.", flush=True)
        if resume_temp_save:  # after the restore: the backup holds a copy of it
            resume_temp_save.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
