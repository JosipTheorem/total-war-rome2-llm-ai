# Experiment log (ROME II)

Only real results. Mark each entry offline / static / in-game.

## 2026-12-20 - Phase 1 survey (static, nothing launched)

- Cloned repo, read the ATTILA reference. Wrote `tools/rome2_pack.py` (stdlib PFH4 reader).
- Static: listed and extracted stock Lua from `data.pack`, `data_rome2.pack`, `gaul.pack`,
  `greeks.pack` into `research/rome2/extracted/` (gitignored). Found `lua_scripts/all_scripted.lua`,
  `episodicscripting.lua`, `events.lua`, and all campaign `scripting.lua` entry points.
- Static: Rome II `empire.retail.dll` has the same Lua stdlib and command-line help strings as ATTILA.
- Survey and recommendation: `docs/agents/rome2/online_survey.md`.

## 2026-12-20 - Phase 2 hello-world (in-game)

Setup: `python bridge/install.py --install` (adds `data/llm_bridge_rome2.pack`, `llm_bridge_mods.txt`,
`llm_bridge/`); launch `Rome2.exe game_startup_mode campaign_load <save> ; llm_bridge_mods.txt;` from
the game root via `python game_controler/launch_rome2.py --save ...`. User data backed up to
`backups/20261220_202850/` (gitignored) before launch.

Results (real, from files written by the game):
- **Unknown 1 solved (in-game):** a mod-type PFH4 pack listed in a mod list file passed on the
  command line is loaded. `logs/mods.log.txt`: `llm_bridge_rome2.pack / this is a MOD pack /
  ... suspicious ... NOT showing the warning window`.
- **Unknown 2 solved (in-game):** our override of `lua_scripts/all_scripted.lua` ran and our module
  wrote `llm_bridge/hello.txt` with `io.open` (relative path = game root):
  `loaded Lua 5.1 io=table os=table loadlib=function debug=table CampaignUI=nil BattleManager=nil GAME=nil events=nil`.
- Bug found: the global `events` is not visible in `_G` from our module (all_scripted runs in its own
  environment). Fixed to read `package.loaded["data.lua_scripts.events"]`; **not yet re-tested**.
- **Blocker:** both existing saves crash the game ~25 s after `campaign_load`, with exit code
  `0xC0000005`, **also without our mod** (tested `llm_test_auto_save_legendary...save` and
  `llm_test_Rome_Cesar_in_Gaul.save`). No Windows Application log entry. Plain `Rome2.exe` with no
  arguments stays up at the menu (60 s observed). Likely cause (unverified): the saves are from an older
  build or a modded setup (both Nov 2025; game build 2026-04-02). Needs a fresh vanilla save.

## 2026-12-20 20:37 - Phase 2 passed with a fresh vanilla save (in-game)

- User made a new vanilla Grand Campaign save `Arverni_test.save` on the current build.
- `python game_controler/launch_rome2.py --save "Arverni_test.save"` -> disposable
  `llm_test_Arverni_test.save`, backup `backups/20261220_203742/`. Loaded, no crash.
- `llm_bridge/hello.txt` (written by the game), in order:
  `events table=table via data.lua_scripts.events` (fix confirmed), `event NewSession`,
  `event WorldCreated` (+2 s), `event UICreated string=Campaign UI` (+9 s),
  `event FirstTickAfterWorldCreated game_interface=userdata via lua_scripts.EpisodicScripting` (+11 s),
  `probe game_interface:model() ok=true type=userdata`.
- Heartbeat via `game_interface:add_time_trigger("llm_bridge_heartbeat", 1.0)` + `TimeTrigger`
  re-arm: 4 -> 18 over ~16 s wall time. Game still running afterwards.
- Conclusion: the older Nov 2025 saves were the problem, not `campaign_load` or our pack.
  Phase 2 exit criteria met (scripted launch of a disposable save, Lua-written proof file, log
  locations: `%APPDATA%\The Creative Assembly\Rome2\logs\mods.log.txt`, `llm_bridge/hello.txt`).

## 2026-12-20 20:42-21:10 - Phase 3 read-only state bridge (in-game, save llm_test_Arverni_test)

Design: the pack holds only a small core (`bridge/lua/llm_bridge.lua`); it polls
`llm_bridge/request.txt` every 0.5 s (`add_time_trigger` + `TimeTrigger`) and `dofile`s the loose
handlers in `llm_bridge/lua/` on every request, so reader changes go live with
`python bridge/install.py --lua-only` (no restart). Python: `python bridge/client.py ping|api|state|events`.

Results (all readback from the running game):
- `api` op: real method lists via metatable scan, saved to `research/rome2/dumps/api.json`.
  `game_interface` has 168 methods (move_to, attack, end_turn, force_diplomacy, create_force,
  grant_unit, set_tax_rate, join_garrison, seek_exchange, ...). No construct/recruit command exists.
  Model 18, world 7, faction 49, character 73, military_force 13, unit 14, region 23 methods.
- Rome II API differences found: `faction:at_war_with()` does not exist -> diplomacy comes from
  `faction:treaty_details()` (`{key = {"current_treaty_at_war", ...}}`); `character_type(key)`,
  `campaign_name(key)`, `forename/surname` are boolean checks taking a key; `faction_attitudes()` returns
  `{key = number}`; `military_force` has no cqi getter; Lua has no `math.huge`.
- **Crash landmine:** `character:is_carrying_troops()` -> native crash (0xC0000005) on a character
  without an army. Found with `state --args trace=1` (last line of `llm_bridge/trace.txt`). Now in the
  reader's DENY list with `routed_in_battle` and `body_guard_casulties`.
- **Crash recovery landmine:** after any unclean exit (crash or `taskkill /F`), the next start with a
  non-workshop mod pack blocks on a `mod_question_dlg` window ("suspicious pack"). A start with no mods
  followed by a graceful close (`taskkill` without `/F`) clears it. `launch_rome2.py` now does this
  automatically when new dumps appear in `%APPDATA%\...\Rome2\crash_report` (dumps moved to
  `backups/crash_reports/`), and deletes stale `request.txt`/`response.json` before launch (a stale
  traced request crashed one session on its first tick).
- Full snapshot: 115 active factions, 76 inactive, 173 regions, 225 unit keys, 92 building keys,
  2 MB JSON, 60 ms in game. Player `rom_arverni`, `main_rome`, turn 1, treasury 4000, tax_level 110,
  1 region (`rom_aquitania_gergovia`, owner check ok), 3 armies, 9 characters (7 general, 1 spy,
  1 colonel), at war with `rom_aedui`, defensive alliance + trade + military access with `rom_pictones`,
  attitudes e.g. aedui -105, pictones 125. Not yet compared value by value against the game UI.

## 2026-12-20 21:05-21:14 - Phase 4 first command block (in-game)

Commands are a whitelist in `bridge/lua/live/commands.lua` (hot-reloaded); every argument is validated
data. Live checks with readback: `python bridge/live_check.py move tax war_peace trade stance garrison end_turn`.
Results and evidence: `docs/agents/rome2/capability_matrix.md`. Highlights:
- pass: move, move out of settlement, join_garrison, stance ambush/default, set_tax_rate, declare_war,
  forced peace, forced trade agreement, end_turn (turn 1 -> 2, back to player turn on its own).
- `set_tax_rate(faction, n)` takes a band 0..4 (levels 70/90/110/130/150), not a percentage.
- `join_garrison` needs `settlement:<region_key>:<settlement_key>`; keys come from the
  `campaign_map_settlements` DB table, generated into `llm_bridge/lua/settlement_keys.lua` at install
  (the map labels only cover visible settlements, 12/173).
- `leave_garrison` had no effect; moving out with `move_to` works.
- UI access found: `EpisodicScripting.m_root` (UIComponent root with Find/SimulateClick/SimulateKey) and
  `EpisodicScripting.CampaignUI` - candidate route for recruitment/construction/research without a DLL.

## 2026-12-20 21:14-21:18 - Phase 4 UI-driven actions (in-game)

`bridge/lua/live/ui.lua` + `bridge/ui_tool.py` dump/click the real campaign UI through
`EpisodicScripting.m_root` (`SimulateClick`, no mouse). `bridge/ui_actions.py` wraps multi-step flows
with readback after each step.
- Recruitment pass: forces list rows are `character_row_<cqi>`; `button_recruitment` opens
  `recuitment_list` with `<unit_key>_recruitable` cards (cost/turns/max visible). Clicking a card queues
  the unit: treasury drops by exactly the card cost (280, 210, 320 verified), unit count 9/20 -> 12/20.
- Research pass: `button_technology` -> click `<tech_key>` card -> `research_queue_idle` false, card
  `researching` (`rom_gaul_military_top_foraging`).
- Construction fail: building options live in `popup_upgrades`, which the game only shows on mouse
  hover; SimulateClick/ForceEvent/SetVisible did not make it actionable. Left for Phase 5.
- Province rows are `row_entry_<province_key>`; settlement panel slots are
  `settlement<N>/building_slot_<M>/<building_key><culture>`.

## 2026-12-20 21:19-22:10 - Phase 6 LLM turn runner (in-game, real `claude` CLI, default model)

`python ai_agent/rome2_turn.py --turns 5`: state -> briefing (~4.6k chars) -> `claude -p` -> JSON orders
(data) -> validated execution via bridge commands / UI actions -> end turn -> wait for next player turn.
Per-turn logs in `research/rome2/runs/<stamp>/turn_NNN.json` (gitignored).

Blocks:
- Block 1 (turn 2): orders ok, end turn appeared stuck. Cause: an earlier `join_garrison` into a settlement
  holding another army opened `unit_exchange` (modal); the end_turn sent while it was open was queued and
  fired later, so the game advanced two turns (2 -> 4) and the runner's `turn == t+1` check missed it.
  Fixed: close `unit_exchange` after each order and before end turn; wait for `turn > t`.
- Block 2 (turn 4): end turn blocked during AI turns by an AI diplomacy proposal (Carnutes: NAP for a 500
  payment) in `diplomacy_dropdown`. Added `read_diplomacy_offer` / `respond_diplomacy_offer` (model decides
  accept/decline) and `dismiss_diplomacy_reply` (`button_set3`). Model declined; AI turn resumed; turn 5.
  Also: info event windows (`events`, e.g. "Research Complete") are accepted automatically; choice events
  go to the model as `pending_event` (default decline if unanswered).
- **Block 3 (turns 5-9): 5/5 turns ended cleanly, model 6-11 s per turn.** Recruitment verified by treasury
  each turn (armies 69 and 71 grew to 15 units). Problem found afterwards: every move/attack order reported
  "OK" but positions never changed. Live test: `move_to` onto a foreign settlement tile is silently rejected;
  a point ~4 tiles short is accepted. Fixed in the runner, and move/attack orders now need a position change
  on readback to count as ok.

## 2026-12-20 22:15-22:25 - Phase 6 block 4 and battles (in-game)

- Block 4 turn 10-11: movement readback now flags `attack` orders that do not move (target 19 tiles away,
  out of reach this turn) -> fallback added: march toward the target.
- AI attack during the AI turn opened `popup_pre_battle` (blocks the turn). Flow verified live:
  `button_autoresolve` -> `autoresolve_panel` (`button_aggressive|balanced|defensive`) -> battle resolves
  -> `popup_battle_results` (`tx_battle_results` "Decisive Defeat", `button_dismiss`). Readback: our army
  69 destroyed, army 71 at 81% average strength; Aedui 251 still 20 units. The AI turn then completed (turn 12).
- Path lookups now prefer visible components (popups hold hidden duplicate ids).
- The runner asks the model autoresolve(+stance)/retreat with the on-screen strength numbers.

## 2026-12-20 22:20-22:28 - Correction: LLM controls AI factions (ATTILA design), turn hold verified

The Phase 6 runner above wrongly played the *human* faction. The project design (ATTILA README) is: the
human plays their faction; LLMs play selected rival AI factions during their turns. Whole ATTILA project
copied into this repo (204 files; ATTILA README/AGENTS/experiment log kept under `docs/agents/attila/`).
Rome II turn hold (`bridge/lua/live/turn_hold.lua`, ops `watch`/`hold_status`/`release`), same pattern as
ATTILA's watcher, verified live on `rom_aedui` (save `llm_test_Arverni_test`):
- `FactionTurnStart` -> `disable_movement_for_faction` + `disable_end_turn(true)` -> native
  `FactionBeginTurnPhaseNormal` -> held at `FactionAboutToEndTurn` (2 turns, turn 14 and 15).
- While held, `move_to` for Aedui armies (after `enable_movement_for_character`): 622 (208,451)->(206,449),
  846 (217,467)->(215,466) pass; 251 (had fought this turn) and 560 (inside Bibracte) did not move.
- Release (`enable_movement_for_faction`, `disable_end_turn(false)`, `end_turn(true)`) -> turn continued to the
  player's turn 15 / 16.

## 2026-12-20 22:29-22:39 - ATTILA state_reader + state_writer running unmodified on ROME II (in-game)

`bridge/lua/live/attila_compat.lua` gives the ATTILA Lua a `cm` backed by ROME II's game_interface
(unknown methods forward by name), routes `print` to `llm_bridge/attila_log.txt`, exposes `_G.events`,
dedupes pending time triggers (ROME II keeps duplicates of a re-armed name -> poll floods), and polyfills
missing engine methods directly in the interface metatables:
`model.character_for_command_queue_index`, `model.military_force_for_command_queue_index` (force id =
general cqi), `military_force.command_queue_index`, `faction.at_war_with/is_trading_with` (from
`treaty_details`), `faction.is_horde` (false), `character.is_politician` (ROME II: `is_polititian`).
The pack core autoboots both scripts once at FirstTickAfterWorldCreated (`llm_bridge/config.lua`).
- `python state_reader/read.py` (ATTILA's) -> 782 KB `state_reader/state.json`, 77 ms in game.
- `python state_writer/write.py --action-json '{"type":"move_to","character_cqi":71,"x":196,"y":448}'`
  -> `status: executed`; readback army 71 (198,450) -> (196,448).
- In a campaign, WM_CLOSE (taskkill without /F) opens a quit dialog; the launcher now tracks whether
  the last session closed cleanly and runs the no-mod recovery start otherwise.

## 2026-12-20 22:40-22:46 - ATTILA watch_turns plays an AI faction on ROME II (in-game, real `claude` CLI)

Fixes needed first: ROME II native stand-in `bridge/lua/live/rome2_native.lua` (loaded through the writer's
`STATE_WRITER_NATIVE_MOCK` hook: version, query_treaty from treaty_details, pop_incoming_offers=[],
diplomacy hook no-ops, recruit_unit via grant_unit; everything else returns "not supported on ROME II yet");
pending-trigger flags cleared in a hook that runs first (the writer re-arms inside its own TimeTrigger hook;
otherwise its poll died after one tick); stale writer instances from repeated boots swallowed holds ->
watch_turns saw a "Lua VM reset" loop; fixed by a fresh session where the core autoboots exactly one
reader + writer.

Run: `python -m ai_agent.faction_ai.watch_turns --agent claude --faction rom_aedui --player-faction rom_arverni
--max-turns 1 --no-process-check --allow-native-diplomacy --auto-battle autoresolve --auto-diplomacy decline`
(human turn ended by the test harness). Result, exit 0:
- `rom_aedui held at FactionAboutToEndTurn` -> state refresh -> claude plan 8.2 s (prompt 7.5 KB + system 12.7 KB)
  -> 6 valid orders, 0 rejected -> executed -> released.
- Model: hold Lugdunensis (4-unit field army, Arverni stronger), seek peace with the Arverni, NAPs with
  Sequani, Treverii, Massilia, Pictones.
- Writer acks: `faction_offers_peace_to_other_faction` -> "cm.faction_offers_peace_to_other_faction unavailable";
  `propose_deal` x4 -> "not supported on ROME II yet". These are the next Rome II gaps (AI-evaluated diplomacy).

## 2026-12-22 10:23 - ROME II process check and Aedui block stopped on quota

No running Rome2.exe. Lua-only sync reported current pack and no conflicts. Launcher recovery
closed unmodded PID 4312 cleanly. Backup backups/20261222_102327, test PID 6816,
llm_test_Arverni_test.save. Early ping during load timed out after 5 s. After FirstTick and
successful autoboot, ping returned ticks=12. Reader showed rom_arverni, player turn 1,
campaign_name=rome2_compat. Dry run detected the process. Overlay window lookup found the
running game (window title Total War: ROME 2). No F9 interaction tested.

Ran watch_turns with --agent claude --faction rom_aedui --player-faction rom_arverni
--max-turns 5 --allow-native-diplomacy --auto-battle autoresolve --auto-diplomacy decline
--construction native and isolated memory under research/rome2/dumps/block1. Default process
check connected. Observer peace via make_peace removed rom_aedui from Arverni's at_war_with
([rom_aedui] to [] on fresh read). End turn reached FactionAboutToEndTurn hold for rom_aedui.
Lua log also showed partial_error on a treaty query and unsupported probe_terrain_map.
Claude reported its five-hour limit, reset 12:40pm Europe/Zagreb. Stopped per live guide.
Result status error, release_status released, turns_handled 0. No orders or multi-faction block.
Events progressed to rom_ardhan, debug_hooks showed one writer hook and zero pending.
Reader returned player turn 2. Closed test PID with taskkill /F (next launch needs recovery).
Restored all 7 saves including 3 pre-existing llm_test saves and preferences.script.txt.
SHA-256 matched all 8 backup files. Dry run after teardown detected no Rome2.exe.

Post-run changes isolated the cached Rome2.exe check from legacy ATTILA launcher/installer
defaults. Campaign-name predicate added to compat and synced via --lua-only while game closed,
pending live verification. Offline Rome II tests 3/3. Controller tests 26/27, legacy ATTILA
real-install dry run failed validation of empty used_mods.txt. No changes to that install.
