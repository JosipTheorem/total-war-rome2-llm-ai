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
- `video/matches/four_romes_augustus.json` — Imperator Augustus with four LLM sides (Octavian, Antony, Lepidus, Pompey), observer Armenia (`video_augustus.save`).

### More than two sides
- `sides` takes two or more factions. Each side may set its own `prompt_file` and `extra_prompt`.
- `rival_goal`, `team_goal`, `ally_lock` and `isolate_sides` need exactly two sides; the runner refuses them otherwise.
- A side without regions prints `[SIDE OUT]` and the match goes on. It ends (`[MATCH OVER]`) when at most one side has regions.
- Optional keys: `plan_ahead` (`early`/`off`), `front_agent_mode` (`same`/`faster`), `strategic_thinking`, `treaty_rules` (`attitude`/`interest`; with `interest`, the sides are not forced to refuse each other's treaties because the game counts them as enemies).
- Letters between courts depend on the prompt: with the Legend prompt alone, no plan in the 30-turn and 5-turn ROME II runs contained one.
- First live run with four filmed sides: `video/four_romes_trial_2t` (2 turns, 30 December 2026). A 3-turn trial without OBS followed the same day, see the experiment log.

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
Prefer `<run_dir>/checkpoints/own_turn_<NNN>.save` (see section 6). Every block also saves `autosave_after_turn_<NNN>.save`. Resume with:
```powershell
python -u video/film_match.py --match video/matches/rome_vs_carthage_grand.json --label <run_name> --resume-checkpoint video/<run_name>/checkpoints/own_turn_006.save --target-turn 11 --block 5
```

---

## 4. Outputs & Post-Run Summary

Each run writes into `video/<run_name>/`:
- `strategic_frames/turn_NNN.png` — Full-colour Faction Ownership strategic map frame per turn.
- `strategic_map_timelapse.mp4` — Stitched timelapse of all `strategic_frames/turn_*.png`.
- `pan_turn_NNN_<name>.mp4` — 3D campaign camera pans recorded at each block boundary.
- `snapshots/turn_NNN.json`, `turn_reports.jsonl`, `turn_logs.jsonl`, `captures.json`, `end_turns.json` — Full match telemetry.
- `checkpoints/own_turn_NNN.save`, `autosave_after_turn_NNN.save` — Resumable campaign checkpoints.
- `turn-audit.jsonl` — Every prompt, answer, order, game reply and result. The best source for finding bugs.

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

---

## 6. Long Matches: What 200 Turns Taught Us

Learned on `video/four_romes_50t` (four Romes, 30-31 December 2026). Everything here was seen live unless it says otherwise.

### Time and quota
- One End Turn took 92 s at the median and 166 s at most, with three to five AI sides on low. The 30-turn match with two sides took 52 s.
- Quota decides the length, not time. With Claude, Codex and agy on one side each, one ChatGPT 5-hour window covered about 32 turns.
- **A usage limit costs the side its turn.** The runner pauses and probes until the AI answers again, but it goes on from there; the lost turn is not played again. Stop, and resume from the `own_turn` save of the lost turn.

### Saves and resuming
- `checkpoints/own_turn_NNN.save` is written in the observer's own turn. **Resume from this one.** Nothing is played twice and no gold is lost.
- `autosave_after_turn_NNN.save` is written inside an AI round. That round is played again after loading.
- `checkpoints/memory_turn_NNN/` holds the rulers' memory. The runner puts it back on resume and cuts the later turns out of the audit and turn logs (copies: `*.before_resume_*`).
- **Letters are not put back.** Move the files in `chat/` with `turn` >= the resumed turn to another folder first, or the courts read letters from a turn that never happened.
- Only the newest six `own_turn` saves and every fifth one (6, 11, 16 ...) are kept. To reload any other turn later, copy them away while the match runs (`checkpoints/clip_saves/`).
- Resume with `--target-turn`; `--turns` counts from the loaded turn. The console log is overwritten if you redirect to the same file, so copy it first.
- Python, Lua and match settings are read only at the start. A fix made during a match needs a stop and a resume.

### `control.json`
- `approved_until_turn` must be **above** the gate's turn, or the match stays in `waiting_review`. Gates come every `--block` turns counted from turn 1 (6, 11, 16 ...), also after a resume.
- Keep `pan_shots` empty (`[]`). Any list in it replaces the automatic battle shots.
- A new match run over an old folder keeps the old `control.json`. Check it before the start.

### Camera
- Every 5 turns `_battle_shots` films captured cities, sieges and attacks, and fills quiet blocks with border cities. Fixed `pan_shots` from the match file showed empty land most of the time.
- After every turn up to four still clips show cities that were taken or besieged (`pan_turn_NNN_clip_*`).
- `--clip name:region` with `--resume-checkpoint` loads a save, films and quits without any AI. Use an own `--label` (`four_romes_clips`). Good for before/after pictures. The game must be closed.
- A single place is filmed as a still shot. Never send `scroll_camera` with one point to where the camera already is: the game's scripts froze after that once.
- Region keys must be exact. A wrong one only fails that shot.

### Pictures
- The strategic map sits at a different height after each restart. Align the frames before making the timelapse (`video/four_romes_50t/tools/align.py`, needs Pillow).
- The runner hides the map tooltip and confirms the "Duty Calls" window (new general). Steam pop-ups are not handled and do get recorded.

### Prompts and sides
- Letters need a character prompt that asks for them. Gemini Helium wrote almost none, even with `letters_by_character`; Claude, GPT and Gemini Neon did.
- `treaty_rules: "interest"` is needed if sides should make deals with each other. By default the game's attitude made them refuse everything.
- `court_history_turns: 8` keeps promises alive. With the default a court forgot a deal made by letter six turns earlier.
- Courts can only write and deal after they have met.
- Changing a prompt in the middle of a match changes the story. Write the turn down and say it in the video.
- Side effects to expect: the game's own AI builds before a side's orders arrive, so a side's money and food are not only the model's doing.

### At every gate, check
1. Model errors and `GATE] paused` lines in the console log.
2. Cities, armies, food and gold per side. Count armies inside cities too; simple position lists leave them out.
3. Refused orders in `turn-audit.jsonl` (`writer_receipts` with `ok` not true, `rejected_orders`).
4. Armies that did not move for several turns although they had orders.
5. A few clips, as a contact sheet.

Open bugs from this match: `docs/agents/HANDOFF.md`, section "January 1, 2027".
