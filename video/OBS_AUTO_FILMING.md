# ROME II OBS Auto-Filming Reference

Technical reference for `video/obs_auto_film.py`, `video/film_match.py`, and `video/review_block.py` on **Total War: ROME II** (live-verified with OBS Studio 33.0.3).

---

## 1. OBS Setup & Scene Isolation

- **WebSocket:** Reads port and password automatically from `%APPDATA%\obs-studio\plugin_config\obs-websocket\config.json` (OBS WebSocket v5).
- **Dedicated scene:** `"ROME II LLM AI capture"`
- **Window Capture input:** `"ROME II window (LLM AI)"` (`window_capture`, target `Total War: ROME 2:Rome2:Rome2.exe`, capture method `WGC` = `2`, cursor hidden).
- Existing user scenes and ATTILA scenes are never modified; the previous active scene is restored when `film_match.py` exits.
- If OBS is not already running, `film_match.py` launches `obs64.exe --minimize-to-tray --disable-shutdown-check`, creates a `.obs_sentinel` marker, and closes OBS cleanly on exit via `taskkill /PID <pid>` (never `/F`). If you already had OBS open, it leaves OBS running.

---

## 2. ROME II Strategic Map & Shroud Behaviour

All live-verified across Grand Campaign (173 regions), Caesar in Gaul (52 regions), Imperator Augustus (187 regions), and Divide et Impera (187 regions):

- **Shroud reveal:** `state_writer` action `reveal_shroud` (`shroud_enabled: false`) reveals every region on the map. Unlike ATTILA, ROME II colours **all** regions (including unmet distant factions) on the first Strategic Map open (`colour_score` typically `0.27–0.42`, `repaints=0`).
- **UI component paths** (relative to root, without a leading `root/`):
  - Open Strategic Map (from campaign HUD): `layout/radar_things/radar_parent/button_tactical_map`
  - Close Strategic Map (while open): `campaign_tactical_map/tactical_hud/radar_menu/button_tactical_map`
  - Open check: `campaign_tactical_map` visible
  - Faction Ownership filter (default selected): `campaign_tactical_map/tactical_hud/radar_menu/radar_mode_toggles/radar`
  - Diplomatic Status filter (repaint fallback): `campaign_tactical_map/tactical_hud/radar_menu/radar_mode_toggles/diplomacy_status`
- **Click method:** ROME II `UIComponent` uses `SimulateClick` (handled by `select_strategic_filter` in `state_writer/scripting.lua` with `SimulateLClick` fallback).

---

## 3. ROME II Camera Controls (`set_camera` & `scroll_camera`)

- **`set_camera` (`region_key`, `zoom`, `bearing`, `height`):**
  - **Zoom semantics in ROME II:** higher `zoom` is **closer to the ground** (`0.85` = close-up over a city, `0.60–0.65` = regional theatre view, `0.55` = wide strategic sweep).
  - `scroll_camera` inherits the zoom set immediately before it.
- **`scroll_camera` (`region_waypoints`, `duration`):**
  - Resolves each `region_key` to settlement coordinates via `cm:model():world():region_manager():region_by_key(key)` (guarded with `pcall` if a key does not exist in the active campaign).
  - Starts OBS recording, sweeps through the waypoints, stops recording, and moves the MP4 into `<run_dir>/pan_turn_NNN_<name>.mp4`.

---

## 4. `obs_auto_film.py` CLI Commands

```powershell
# Check OBS WebSocket connectivity
python video/obs_auto_film.py check

# Take one PNG screenshot of the active scene
python video/obs_auto_film.py screenshot --out frame.png

# Start / stop / check OBS recording
python video/obs_auto_film.py record status

# Stitch turn_*.png into an MP4 timelapse
python video/obs_auto_film.py stitch --in-dir video/<run>/strategic_frames --out video/<run>/strategic_map_timelapse.mp4 --fps 4

# Build MATCH_STORY.md + match_stats.json from a run directory
python video/obs_auto_film.py summarize-run --run-dir video/<run>
```

---

## 5. Known ROME II Filming Pitfalls

1. **Fresh Turn 1 intro flyby & popups:** `New - ...` saves start with a camera flyby plus `"Objective Issued!"` and advisor windows that block `button_tactical_map`. `film_match.py` sends a non-activating `WM_KEYDOWN`/`WM_KEYUP` Escape (`PostMessageW`) and clicks `advice_interface/button_close`, `events/button_tick`, and `events/button_accept` before opening the Strategic Map.
2. **Campaign-specific region keys:** Grand Campaign uses `rom_*`, Caesar in Gaul uses `gaul_*`, Imperator Augustus and Divide et Impera use `emp_*`. Passing a `rom_*` key on an `emp_*` map is now safely ignored by `state_writer/scripting.lua`, but pans will skip unknown waypoints.
3. **Windowed / borderless capture:** ROME II should be running in windowed or borderless mode (not minimized) so WGC window capture produces non-blank frames.
