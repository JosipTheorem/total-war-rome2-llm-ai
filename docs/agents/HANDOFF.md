# Handoff: ATTILA LLM AI -> Total War: ROME II

Paste the block below into a new agent session (working directory: this repo).

---

You are continuing the port of the ATTILA LLM AI project to Total War: ROME II.

**Repo:** this folder (GitHub `JosipTheorem/total-war-rome2-llm-ai`, branch
`main`; commit with short titles only, push, never force-push). **ATTILA reference (read-only):**
a clone of `JosipTheorem/total-war-attila-llm-ai`. **Game:** ROME II Steam,
found by `game_controler/rome2_paths.py`, build 2026-04-02.

**The goal (do not get this wrong):** the whole ATTILA project is cloned into this repo. The human plays
their own faction; LLMs (claude/codex/agy/Ollama) play selected rival AI factions during those factions'
turns, exactly like ATTILA. Your job is to make ROME II answer ATTILA's state_reader/state_writer file
protocol well enough that ATTILA's Python (`ai_agent/faction_ai/watch_turns.py` etc.) plays AI factions with
all its features. Do not write bots for the human faction (an earlier attempt, `ai_agent/rome2_turn.py`, did
that by mistake; it is a dead end kept only as a reference for UI flows).

**Read first:** `AGENTS.md`, `docs/agents/rome2/architecture.md` (how control works + landmines),
`docs/agents/rome2/capability_matrix.md`, `docs/agents/experiment-log.md` (last sections),
ATTILA's `docs/agents/HOW_TO_RUN_LIVE_TESTS.md` and `docs/agents/architecture.md` (copied here).

**User preferences:** work autonomously, don't stop to ask permission; probe the running game rather than
relaunching; the user watches the screen. No Computer Use, screenshots, mouse clicks or `.bat` files. Never
invent results; verify by readback and log real outcomes.

## What is done (all verified in game)

1. Loading: our PFH4 mod pack (`bridge/install.py`) overrides `lua_scripts/all_scripted.lua` and is loaded only
   via our mod list on the CA command line (`game_controler/launch_rome2.py`). Campaign Lua has io/os.
2. File IPC core (`bridge/lua/llm_bridge.lua`, in the pack) + hot-reloaded loose Lua in `<game>/llm_bridge/lua/`
   (`python bridge/install.py --lua-only`, no restart).
3. ATTILA's adapted `state_reader` and `state_writer` Lua run on ROME II via
   `bridge/lua/live/attila_compat.lua` (`cm` shim, forwarding to `game_interface`, interface polyfills) and
   `bridge/lua/live/rome2_native.lua` (Lua adapter for bridge/native/rome2.cpp). The core autoboots them once per
   session. `python state_reader/read.py` and `python state_writer/write.py` work against ROME II.
4. ATTILA turn hold works on ROME II, and ATTILA's `watch_turns` played one full `rom_aedui` turn with
   `claude` (6 valid orders, executed, released, exit 0). Held AI armies can be moved.
5. Launcher safety: user saves backed up, disposable `llm_test_*` save, automatic recovery from the
   "suspicious mod" dialog after crashes / forced kills.
6. Extra ROME II tools: API dump (`bridge/client.py api`), ROME II-native reader/commands, UI reader/clicker
   (`bridge/ui_tool.py`, `bridge/ui_actions.py`) with verified flows for recruitment, research, events, AI
   offers to the player, pre-battle autoresolve and battle results (human faction UI only).

## Resume here (January 1, 2027 - after the 200-turn filmed match)

The longest run so far: `video/four_romes_50t`, Imperator Augustus, turns 1-200, LLM courts for Octavian (Claude Opus),
Antony (GPT Astra), Lepidus (Gemini Neon) and, for a time, Pompey and Egypt. Diary: `docs/agents/experiment-log.md`
from "30 December 2026 - Four Romes". How to film a long match: `video/AI_VS_AI_MATCH_RUNBOOK.md` section 6.
New engine facts: the landmines in `docs/agents/rome2/architecture.md`.

**All code changes from this run are uncommitted** (check `git status` and do not reset). None was ported to ATTILA.

**Fixed and seen live:** raising armies, fleets storming ports, treaties between LLM courts, letters with known
treaties and longer history, buildings of the court replacing those of the stock AI, food shown in build options,
gold lost on loading, the "Duty Calls" window, camera on the action.
Partly: armies marching after a refused attack (8 of 11 in turns 188-200).

**Open, most important first.** Details with turns and army ids are in the user's file
`TODO_PRE_TEST_AUDIT.md` on the Desktop. Counts are from `turn-audit.jsonl`, turns 1-200.
1. Armies and fleets get stuck off Apollonia, for example army 1360 at (402,354), turns 161-190. Cause unknown.
2. 156 of 900 attacks were refused or failed. The court is not told beforehand that a target is out of reach.
3. 399 movement results are `blocked` although the order was accepted.
4. `SET_CAMP` was refused 129 of 248 times, `dismantle_building` 82 of 163 times.
5. `attack_character` raises a Lua error when the target army no longer exists (9 times).
6. The food stop for the stock AI has never triggered, so it is unproven.
7. Front agents hardly run: every new letter switches them off (317 times).
8. A usage limit makes a court lose its turn.
9. 273 of 379 offers to stock factions ended in "declined or settlement unconfirmed"; fixed 1 January 2027, a refusal now reads "<faction> declined <terms>".
10. ROME II closed by itself once, on turn 129. Cause unknown.

## Resume here (December 28 — v0.2.0 ATTILA Parity Complete)

Full ATTILA parity has been ported to ROME II and live-verified (release `v0.2.0`, `ROME_II_LLM_AI_v0.2.0.zip`).
See `docs/agents/rome2/attila_parity.md` and the December 28 section of `docs/agents/experiment-log.md`.

**Verified on December 28 (v0.2.0):**
- Faster End Turns (`PLAN_AHEAD = "early"`, `draft_timing.py`, `early_turn.py`, `change_filter.py`, `front_checks.py`, `prompt_format.py`, `settle.py`, `unfinished_orders.py`, `later_orders`, `drop_prepared_from_last_result`), 10 ms character-event poll throttling, `state_reader` attitude cache & `rebels` safe export.
- Simple mode (`simple_mode.py`, rival picker), automatic rivals (`auto_rivals`, `biggest_nearby`, per-campaign `campaign_slots.json`), and all 5 built-in personality archetypes.
- Player2 (`ai_agent/player2_agent/`) verified live on ROME II (`rom_aedui` Turn 5, 7 valid orders, 0 rejected).
- Usage-limit detection (`ai_agent/usage_limits.py`) and `--native-ai-fallback` verified live via simulated Claude 5-hour limit (`rom_sequani` cleanly unlocked and handed to ROME II's native AI while other rivals kept playing).
- Packaged `v0.2.0` (`ROME II LLM AI.exe --worker`) verified live with 3 automatic rivals each across Grand Campaign (3 turns, Haiku low), Caesar in Gaul (2 turns, Luna low), Imperator Augustus (2 turns, Haiku low), and Divide et Impera (2 turns, Luna low).
- **OBS Auto-Filming (`video/`):** Ported `obs_auto_film.py`, `film_match.py`, `review_block.py`, and match configs (`video/matches/`), plus ROME II filming guides (`video/AI_VS_AI_MATCH_RUNBOOK.md`, `video/OBS_AUTO_FILMING.md`). Live-verified `--diag-filter` across Grand Campaign, Caesar in Gaul, Imperator Augustus, and Divide et Impera; completed a full 5-turn filmed match (`video/rome_vs_carthage_5t/`, Rome vs Carthage on Haiku low) with timelapse, 4 named pans, `repan_seq`, clean stop, checkpoint resume, and `summarize-run`; and verified Duel (`isolate_sides`) & Partners (`ally_lock`) modes live.

## Resume here (December 24)

Read the December 24 sections of experiment-log.md and the matrix first.
Check git status -sb and git log -5, and preserve anything newer.

**Verified on December 24.**
- v0.1.6 only changes the look (`campaign_data/launcher/look.py`, `web/styles.css`).
  The live campaign runs below were made with v0.1.5.
- Packaged v0.1.5, three rivals each: Gaul, Augustus, DEI and Rome, see the
  last log section.
- Peace offers to the player: accept, decline, replay, stale, expired.
- Ally attacked and dilemma windows of ROME II for automatic answers.
- Treaty cancellation through the engine: pact, defensive, military.
- Mods: `bridge/mods.py` reads data from every active pack. DEI played T1 to
  T12 with Haiku Low in an isolated data folder. No DEI-specific code.
- `raise_army` uses the stock AI's own creator with the engine's cap and price.
- Settlement grants saved while unbilled were charged once after a reload.
- Stances in the field, field attacks, taking over a siege, assault.
- Exact movement left, recurring income and expenses.
- Stock AI offers sent for a watched rival are declined, and it cannot declare
  war or offer for one. The lock is cleared on stop and on load.
- Player proposals answered by the court, rival proposals in the game's window.
- Ground types, strait crossings, client states, satrapies.
- Loading auto_save.save: the writer holds the round until the courts are armed.
- A movie during a held turn. DEI attacks, construction and population charges.
- F9 over the live game and chat with two courts.

**Landmines.**
- NEVER send an active treaty through the negotiation term builder. It
  crashed the game twice. Cancellation has its own path.
- `action_points_remaining_percent` only returns 0 or 100. Use movement_spent.
- After an assault the siege and pending battle objects are gone. Do not read
  them. Read the city owner on the next snapshot.
- Buttons in hidden containers claim to be visible. Walk from the root.
- The bridge is silent during a movie. That is not a crash. client.keep_waiting
  covers all waits.
- Numbers in the game's Lua are 32-bit floats. Never add seconds to os.time().
- Never release a held turn while pending_battle is active.
- `reload_native` swaps the DLL and rome2_native.lua. Stop the watcher first.
  Changes to state_reader or state_writer need a new session.
- Never load a vanilla save with mods, or the other way round.

**Open.**
- Payments by instalments from the player are refused, not live tested.
- Loading the writer again in a running game (boot_attila force=1) leaves the
  old copy answering. Start a new session instead.

**Test setup.** Use a separate ROME2_AI_DATA_DIR and disposable saves. Take a
SHA-256 baseline first. Tests use Claude Haiku at low effort. No Computer Use,
mouse, screenshots, batch files or battle control. Restore the normal bridge
configuration afterwards. Never commit saves, dumps or binaries.

## Dev loop cheat sheet

```
python bridge/install.py --install                    # game closed
python game_controler/launch_rome2.py --save "Arverni_test.save"
python bridge/install.py --lua-only                   # live Lua update (not the pack core)
python bridge/client.py ping | api | state | events   # ROME II-native ops
python bridge/client.py debug_hooks                   # hook counts; one writer per session
python state_reader/read.py ; python state_writer/write.py --action-json '{...}' --turn-phase immediate --wait
python bridge/ui_tool.py dump <path> --depth 3 --visible
type "<ROME II folder>\llm_bridge\attila_log.txt"   # ATTILA Lua output
```

Ending the human turn in tests: `python -c "import sys; sys.path.insert(0,'.'); from bridge.client import
request; print(request('cmd','name=end_turn'))"` (close `unit_exchange`/event windows first, see
`bridge/ui_actions.py`). After a dirty session (repeated `boot_attila force=1`, crash) restart the game.
