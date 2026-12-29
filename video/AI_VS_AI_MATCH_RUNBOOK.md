# ROME II AI vs AI Filmed Match Runbook

> **Live-verified on Total War: ROME II** (Grand Campaign, Caesar in Gaul, Imperator Augustus, and Divide et Impera).
> No Computer Use, no mouse clicks, no desktop screenshots — OBS captures the ROME II window directly over WebSocket while `video/film_match.py` drives the game and camera over file IPC.

---

## 1. One-Line Start Command

```powershell
python -u video/film_match.py --match video/matches/rome_vs_carthage_grand.json --label <run_name> --turns 5 --block 5
```

Example match configs in `video/matches/`:
- `video/matches/rome_vs_carthage_grand.json` — Rome vs Carthage on Grand Campaign (`Arverni_test.save`, observer `rom_arverni` neutral, both on Claude Haiku `low`, `imperial: "hybrid"`).
- `video/matches/rome_vs_carthage_duel.json` — Same pair with `isolate_sides: true` (locked war between the two sides, peace with everyone else).
- `video/matches/rome_and_carthage_partners.json` — Same pair with `ally_lock: true` and `allies_defend: true` (locked peace/trade/alliance between the two sides).
- `video/matches/gaul_diag.json`, `video/matches/augustus_diag.json`, `video/matches/dei_diag.json` — Diagnostic configs for Caesar in Gaul, Imperator Augustus, and Divide et Impera (`emp_*` region keys).

---

## 2. Pre-Flight Diagnostic (`--diag-filter`)

Before a long run on a new save or mod, run a fast 1-turn capture & pan diagnostic (no LLM calls):

```powershell
python -u video/film_match.py --match video/matches/rome_vs_carthage_grand.json --label diag_test --diag-filter
```

This verifies:
- OBS WebSocket connection and dedicated `"ROME II LLM AI capture"` scene.
- `reveal_shroud` + Strategic Map open/close + Faction Ownership colour fill (`colour_score`).
- 3D campaign camera `scroll_camera` pan recording.
- Clean teardown and save/config restoration.

---

## 3. Block-by-Block Filming, Review, Re-pan & Resume

When `--block N` is smaller than `--turns T`, `film_match.py` pauses at the end of every block, writes `waiting_review` to `<run_dir>/status.json`, and waits for `<run_dir>/control.json`.

### Inspect a finished block
```powershell
python video/review_block.py video/<run_name> <block_end_turn> --block <N> --sheets video/<run_name>/review
```
This prints End Turn timings, per-faction orders/errors/hold times, region & treasury changes, capture health, and builds contact sheets (`frames_<turn>.jpg` and `pan_turn_<turn>_*.jpg`).

### Request an extra pan before continuing (`repan_seq`)
While the state is `waiting_review`, edit `<run_dir>/control.json`: raise `repan_seq` by one and set the shot. One extra pan is recorded per increase.
```json
{
  "repan_seq": 1,
  "pan_name": "sicily_repan",
  "pan_waypoints": ["rom_magna_graecia_bruttium", "rom_magna_graecia_lilybaion", "rom_africa_zeugitana"],
  "pan_camera": {"zoom": 0.65}
}
```
Keep the other keys of the file. The console prints `[GATE] re-recording pan`, and the clip is added to `captures.json`. A `pan_shots` list in the same file replaces the match's shots at the next block.

### Continue or stop cleanly
- **Continue to next block:** set `approved_until_turn` in `control.json` to a turn above the current one.
- **Leave a `paused` state (model limit, failed frames):** raise `resume_seq` by one in `control.json`.
- **Stop cleanly (saves checkpoint & restores saves):** write `{"stop": true}` to `control.json`.

### Resume from a checkpoint
Every block saves `<run_dir>/checkpoints/autosave_after_turn_<NNN>.save`. Resume from it with:
```powershell
python -u video/film_match.py --match video/matches/rome_vs_carthage_grand.json --label <run_name> --resume-checkpoint video/<run_name>/checkpoints/autosave_after_turn_004.save --target-turn 6 --block 5
```

---

## 4. Outputs & Post-Run Summary

Each run writes into `video/<run_name>/`:
- `strategic_frames/turn_NNN.png` — Full-colour Faction Ownership strategic map frame per turn.
- `strategic_map_timelapse.mp4` — Stitched timelapse of all `strategic_frames/turn_*.png`.
- `pan_turn_NNN_<name>.mp4` — 3D campaign camera pans recorded at each block boundary.
- `snapshots/turn_NNN.json`, `turn_reports.jsonl`, `turn_logs.jsonl`, `captures.json`, `end_turns.json` — Full match telemetry.
- `checkpoints/autosave_after_turn_NNN.save` — Resumable campaign checkpoints.

Generate the narrative summary & stats JSON after (or between) blocks:
```powershell
python video/obs_auto_film.py summarize-run --run-dir video/<run_name>
```
Writes `MATCH_STORY.md` and `match_stats.json` inside the run directory.

---

## 5. Safety Rules

- **Disposable saves only:** `film_match.py` backs up `auto_save.save`, `Quick Save.save`, and `preferences.script.txt` on launch and restores them on exit.
- **Dedicated OBS scene:** Uses `"ROME II LLM AI capture"` / `"ROME II window (LLM AI)"` and restores your previous active scene on exit. Never touches ATTILA or personal scenes.
- **Clean OBS shutdown:** Only closes OBS if `film_match.py` started it (via graceful `taskkill /PID` without `/F`, never `/F`).
- **Fresh Turn 1 saves:** Intro flybys and `"Objective Issued!"` / advisor popups are dismissed automatically via non-activating Escape + UI button clicks (`advice_interface/button_close`, `events/button_tick`, `events/button_accept`).
- **Modded campaigns (e.g. Divide et Impera):** Use `"mods": "launcher"` and campaign-specific region keys (`emp_*` for DEI and Imperator Augustus; `gaul_*` for Caesar in Gaul; `rom_*` for Grand Campaign).
