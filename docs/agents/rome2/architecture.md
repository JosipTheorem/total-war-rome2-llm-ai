# ROME II control architecture

Goal: run the ATTILA LLM project (copied 1:1 into this repo) on Total War: ROME II. The human plays their
own faction; LLMs play selected rival AI factions during those factions' turns. The adapted watcher, launcher and bridge retain ATTILA's file protocol.

Read with: `docs/agents/experiment-log.md` (what was verified, with evidence),
`docs/agents/rome2/capability_matrix.md` (status per capability), `docs/agents/attila/` (ATTILA docs).

## Layers

```
Adapted Python watcher               state_reader/request.txt -> state_reader/state.json
  watch_turns / executor / planner   state_writer/command.json -> state_writer/result.json (+ results/)
        |  plain files in <repo>/state_reader and <repo>/state_writer (dev mode, app_paths.py)
ROME II process
  data/llm_bridge_rome2.pack          mod pack, loaded only through our mod list on the command line
    lua_scripts/all_scripted.lua      stock file + guarded require of the core
    lua_scripts/llm_bridge.lua        core (needs a game restart to change)
  <game root>/llm_bridge/             loose, hot-reloadable files (python bridge/install.py --lua-only)
    config.lua                        generated: absolute IPC dirs, autoboot flag
    lua/handlers.lua                  dev ops: ping, api, state, events, cmd, ui_dump, ui_click, ui_call,
                                      watch, hold_status, release, boot_attila, debug_hooks
    lua/attila_compat.lua             `cm` shim + engine polyfills for the ATTILA Lua
    lua/rome2_native.lua              Lua adapter for the ROME II x86 bridge
    rome2_<digest>.dll                campaign engine calls, build-specific
    lua/attila/state_reader.lua       copies of ATTILA's state_reader/scripting.lua (unmodified)
    lua/attila/state_writer.lua       adapted state_writer/scripting.lua
    lua/settlement_keys.lua           generated from the active packs (never committed)
    hello.txt, heartbeat.txt, attila_log.txt (all ATTILA print() output), request.txt/response.json
```

## How the pieces work

- **Loading (verified):** ROME II has no script extender. `bridge/install.py --install` builds a PFH4 *mod* pack
  that overrides `lua_scripts/all_scripted.lua` (stock content read from the user's `data_rome2.pack` + a hook).
  `game_controler/launch_rome2.py` starts `Rome2.exe game_startup_mode campaign_load <save> ; llm_bridge_mods.txt;`
  (same CA command line as ATTILA). Normal launches without our mod list are untouched.
- **Core (`bridge/lua/llm_bridge.lua`):** registers event callbacks in the `data.lua_scripts.events` table (the
  global `events` is not visible from our module), polls `llm_bridge/request.txt` every 0.5 s with
  `add_time_trigger` + `TimeTrigger`, and `dofile`s the handlers on every request. At `FirstTickAfterWorldCreated`
  it autoboots the ATTILA reader + writer once (`config.lua`).
- **Compat (`attila_compat.lua`):** gives ATTILA's Lua the `cm` it expects. Implemented: `add_listener`,
  `remove_listener`, `model`, `add_time_trigger` (deduped: ROME II keeps duplicate pending triggers), `ui_root`,
  `get_local_faction`, saved values, `end_turn`. Any other `cm:x(...)` forwards to `game_interface:x(...)`
  (ROME II shares most names: move_to, attack, join_garrison, disable_end_turn, force_*, ...). Exposes
  `_G.events`, `_G.CampaignUI`, `_G.UIComponent`; sends `print` to `llm_bridge/attila_log.txt`.
  **Polyfills** are written into ROME II's interface metatables: `model.character_for_command_queue_index`,
  `model.military_force_for_command_queue_index`, `military_force.command_queue_index` (force id = general cqi;
  ROME II forces have no cqi), `faction.at_war_with/is_trading_with` (from `treaty_details`), `faction.is_horde`
  (false), `character.is_politician` (ROME II spells it `is_polititian`).
- **Native bridge** loads through the existing STATE_WRITER_NATIVE_MOCK interface.
  Build with `python bridge/native/build.py` before source installation. The installer
  writes a content-named x86 DLL and native_path.lua. Each entry checks the SHA-256
  of empire.retail.dll once before using game interfaces. Reinstall loose files
  and run `python bridge/client.py reload_native` between tests. Writer and compat
  edits require a fresh campaign session. Stop negotiation reporting before a reload.
  The bridge reads health, queues paid construction, reads muster and recruits
  provincial units. It also issues field and settlement attacks, manages sieges,
  reorganizes units and appoints commanders. Force IDs change on appointment.
  Initial army creation uses create_force. The local settlement fallback charges
  delivered units with stock-price incidents and reserves pending costs.
- **Turn hold:** ATTILA's own mechanism works unchanged on ROME II: `FactionTurnStart` ->
  `disable_movement_for_faction` + `disable_end_turn(true)` -> native `FactionBeginTurnPhaseNormal` ->
  held at `FactionAboutToEndTurn` -> LLM orders -> `enable_movement_for_faction`, `disable_end_turn(false)`,
  `end_turn(true)`.

## Separate Lua-only tools built before the ATTILA port (still useful)

- `bridge/lua/live/state_reader.lua` + `bridge/client.py state|api|events`: a ROME II-native reader and the API
  discovery dump (`research/rome2/dumps/api.json`, gitignored): real method lists of every interface.
- `bridge/lua/live/commands.lua` + `bridge/live_check.py`: whitelisted commands with readback checks.
- `bridge/lua/live/ui.lua`, `bridge/ui_tool.py`, `bridge/ui_actions.py`: read and click the real campaign UI
  through `EpisodicScripting.m_root` (`SimulateClick`, no mouse). Verified for the *human* faction: recruitment,
  research, event windows, AI diplomacy offers to the player, pre-battle autoresolve, battle results.
  The UI cannot act for AI factions.
- `bridge/lua/live/turn_hold.lua`: first ROME II hold prototype (ops `watch/hold_status/release`); superseded by
  ATTILA's writer holds.
- `ai_agent/rome2_turn.py`: **wrong design** (played the human faction). Keep only as a reference for the UI
  flows; do not extend it.

## Landmines (all verified live)

- `character:is_carrying_troops()` crashes the game natively on characters without an army (in the
  denylist of the ROME II reader). ATTILA's rule also stands: never call `routed_in_battle()` /
  `body_guard_casulties()`.
- After any unclean exit (crash or `taskkill /F`) the next start *with a mod pack* blocks on a
  `mod_question_dlg` window. One start without mods + a graceful close clears it. `launch_rome2.py` does this
  automatically (crash dumps or `clean_exit=false` in `llm_bridge/last_launch.json`).
- In a campaign, WM_CLOSE (`taskkill` without `/F`) opens a quit dialog and stops TimeTriggers; it only exits
  cleanly from the main menu.
- Re-booting the ATTILA scripts inside a running session (`boot_attila force=1`) leaves older writer
  instances polling `command.json`; `watch_turns` then loops on "Lua VM reset". Restart the game instead.
- `move_to` onto a foreign settlement tile is silently ignored; target a point a few tiles short.
  `attack` on a target out of reach this turn is ignored. `leave_garrison` does nothing; `move_to` out works.
  `join_garrison` needs `settlement:<region_key>:<settlement_key>`.
- `set_tax_rate(faction, band)` takes band 0..4 (levels 70/90/110/130/150), not a percentage.
- ROME II Lua has no `math.huge`. `character_type(key)`, `campaign_name(key)`, `forename/surname` are boolean
  checks taking a key.
- `action_points_remaining_percent` is not a reliable "can move" signal yet (ATTILA: 0 = full, 100 = spent).
  `movement_percent` in snapshots and receipts is movement **spent** (0 = fresh). The briefing's
  `movement_remaining_pct` is the opposite.

Added from the 200-turn match of 30-31 December 2026:

- `move_to` answers `executed` with `ret=nil` even when the army does not move. Only the position afterwards counts.
- An attack the engine cannot carry out this turn is refused ("engine refused garrison attack" / "field attack") and
  the army keeps standing. `run_turn._marches_after_refused_attacks` then marches land armies towards the target.
- In the observer's own turn many AI armies have already used their movement. A failed test move there proves
  nothing unless `movement_percent` is low. Always move a second army as a control.
- Armies inside a city have no field position in simple lists. They are not dead.
- The stock AI builds, and demolishes, before the court's orders arrive. `cancel_cai_downgrades` remembers what it began
  (`cai_projects`); `construct_building` may replace it with a refund. Slums: it orders their demolition every turn,
  500 gold each, and the empty slot becomes a slum again within 1-2 turns unless something is built there.
- A save made inside an AI round already contains those orders. `hold_loaded_round` cancels them on loading.
- Buildings use food, armies do not. Food per building is in `building_effects_junction`
  (`bridge/recruitment.py building_food`); for example `rome_military_main_3` uses 4.
- `98B0A0` (attack a settlement): the last argument must be 1 for a fleet, or it stops at a walled port without fighting.
- `Candidates` / `commanders` in `rome2.cpp` need 0x24 bytes. Eight bytes less overwrote a neighbour, and whether it
  crashed depended on the compiler.
- The price of a ship is mostly its hull. Landing odds use `crew_value`, not the ship price.
- The attitude that predicts an answer is the **target's** number, not ours.
- Embarked armies move about 16 tiles a turn. That is the engine.

## Fresh campaigns and diplomacy in 0.1.2

The launch menu supports saved campaigns and an allowlist of new campaign
and player pairs in game_controler/rome2_paths.py. Fresh sessions use
game_startup_mode campaign <campaign> <player> with the bridge mod list.
They back up scripts and saves and skip creating a disposable save file.
The worker checks both observed keys before arming any hold. Wait for the
first tick and heartbeat. A first Gaul start took over 100 seconds.

For a proposal between two watched rivals, the watcher calls the recipient's
existing offer handler before writing the batch. The decision must match
the request ID. The writer forwards that decision to the ROME II Lua
backend. A refusal stops the transaction before payment. Unassigned rivals
evaluate deals through the campaign negotiation system. Negative native gold
means the proposer pays. The bridge verifies both balances and treaty state.
An engine negotiation-close subscriber collects settled AI offers. The Lua
adapter resolves faction names and filters recipients. The watcher delivers
native_outcome reports in the next briefing. During watching, a version-checked
in-memory change to the single campaign AI response call sends unsolicited
AI offers for watched recipients through the native decline routine. Their
terms carry a deferred outcome for counteroffers. Offers to the player branch
off before this call. Unwatched recipients retain the stock evaluator. Normal
shutdown restores the original response and unregisters the listener.
After abnormal watcher exit, restart ROME II before playing on. No changes
are written to the game executable. 

A proposal from the player to a watched rival blocks the campaign thread while
the hook asks the court over ATTILA's pipe (45 seconds at most, then the stock
AI answers). Request fields match ATTILA plus recipient_treasury. War is never
passed on as a question.

## v0.1.3 campaign adapters

The Python terrain loader reads the local data_rome2.pack PPD v1 tile
flags for main_rome, main_gaul and main_emperor. It checks settlement
coordinates against static land tiles. It leaves ground type unknown.
Class 0 is land and class 5 the landing of a strait crossing. The watcher asks
`terrain_map` in the DLL once per campaign and mod list for the ground type and
land bridge of every tile (terrain_cache, .ground) and joins it to the grid.
Without that file the grid still routes, with unknown ground. The prepared writer
finance field regional_tax_income is the sum of region:tax_income().
It is never substituted for recurring income. Reader wealth comes from
region:region_wealth().

The core saves llm_rome2_orders_v1 via save_named_value. At load the
writer decodes the JSON after compat installs the adapter. Recruitment
reconciles by force ID, faction and unit count, reserving unpaid amounts
and advancing a billed count per key. Rows expire after the next round.
Army creation reserves the faction/region before dispatch. Failed
replacement requires a refresh and separate appointment. 

### Mods

Nothing in the bridge names a mod. `bridge/mods.py` resolves the profile's
`mods` value (vanilla, launcher, or a list of pack files) and stores the
result in `mods.json` at install time. The CA launcher file is only read.
Our pack goes first in the list because the first listed pack wins a shared
path. It wraps whichever all_scripted.lua the game would have used.
`PackSet.table` merges a DB table over all packs: a same-named file replaces
lower packs, other files add rows, earlier file names win duplicate keys.
Unreadable mod tables are skipped and listed by the installer.
Any active mod sets native_recruitment_only=true, so units come only from the
engine's own pool with the engine's price. Scripted grants would bypass a
mod's manpower rules.
Armies are raised with `raise_army`, which copies the stock AI (8110D0):
candidates and legal settlements from pool 97F9C0, then creator 7C5ED0, which
refuses above the cap (count 7BDD50, cap 7BDDA0). The writer then queues the
requested units normally. create_force is only a fallback without the DLL.
Factions follow ROME II rules unless their key has an ATTILA prefix.

Trade plus a pact may be negotiated together. Validate the entire offer,
check both relations before dispatch, then require both treaty readbacks
and exact balance deltas. Active terms are never submitted again.
Cancellation is separate: `cancel_treaty` calls the diplomacy manager
methods the engine uses when a treaty lapses (pact 896AE0, defensive 895DC0,
military 895F70). It requires no open negotiation, an active treaty on both
sides and a non-human canceller, and reads both sides back. If a requested
cancellation fails, war on that faction is refused for the turn.

Rival stances call 986230 directly. The script command applies a tick later
and hides refusals. Codes: 2 cannot change now, 4 not allowed here or not
enough movement.
The response hook also declines offers the stock AI sends for a watched
rival to another AI. Offers from the bridge set `bridge_offer` and pass.
The hook stores nothing in the save. The stock lock does: force_diplomacy sets
can_offer false for every watched rival, which also stops its own wars. The
writer saves the locked list (llm_locked_factions) and clears both on load.

Deals and peace for the player use negotiate mode "player". It dispatches the
negotiation and leaves it open, so the game shows its window. Only one can be
open. Military access is term 17 there (turns at relation+0xf0) and term 1
between rivals (relation+0xc). Peace that finds the window busy goes to the
app's queue, whose acceptance checks that war ended in both directions.

auto_save.save resumes inside the AI round, though the first tick still reports
the player's turn. The worker writes state_writer/hold_on_load.txt (expiry and
watched factions) before launch. On first tick the writer disables end turn,
freezes the first watched faction to start, and repeats its events after
`release_loaded_round`. It gives up after 45 seconds.

`keep_waiting` extends any wait while the game runs and heartbeat.txt is old,
which is what a movie looks like.

bridge/client.py locks request.lock around each request and its answer.
