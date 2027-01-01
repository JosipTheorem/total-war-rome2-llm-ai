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

## 2026-12-22 10:45–10:53 — First five Aedui turns with Codex Luna low

Fresh Arverni_test disposable session PID 10416 after clean recovery, backup 20261222_104545.
Used bridge/watch_block.py luna1 rom_aedui with gpt-6-luna low, native construction, native
diplomacy enabled, directed movement, and observer peace verified via reader. Campaign name
now main_rome. Watcher completed 5/5, all five releases executed. Held seconds 2.98, 4.89,
4.07, 3.57, 4.02. Six valid orders, none rejected by validation. T1 no orders, T2 two
unsupported non-aggression proposals (Helvetii and Treverii) plus hold, T3–5 hold. No
movement claimed. Aedui treasury at successive observer readbacks 4022, 4344, 6380, 5721,
7810. T6 retained Lugdunensis and at war with Namnetes.

After the last release a Vivisci declaration of war blocked the human transition. Found two
pages via UI tree, war_declared/tx_header states declare_war then war_declared. Both use
button_ok_war_declared. Concurrent manual bridge probes and the observer driver collided
(ui_dump and ui_click timeouts), watcher joined with pending_count 0. Completed the second
acknowledgement via Lua and saved a fresh reader snapshot at Arverni T6, at war with Vivisci.
Added handler to test driver. Avoid competing for the single request.txt slot.

Live reload_native preserved one writer hook. T6 reader saw 243 unit DB records and nine
Aedui attitudes. query_treaty(all) identified military alliance with Carnutes. Probe cqi 251
returned Cel_Levy_Freemen 210, Cel_Slingers 280, Cel_Youths 320, Cel_Skirm 350.
Two-argument grant_unit with character_cqi:251 or faction-qualified character lookup left
4 units and 7810 gold. A third boolean argument corrupted subsequent model reads (function
values instead of numbers), reader timed out, heartbeat stopped, debug_hooks timed out.
Removed that call. Terminated dirty session and restored all eight files, SHA-256 verified.

## 2026-12-22 10:54–10:56 — Deferred settlement grants and trade

Clean recovery, disposable Arverni_test PID 15160, backup 20261222_105401. Live native reload.
On observer T1 grant_unit with full Aedui settlement address added Cel_Slingers to general
251 (4 to 5) by next reader snapshot. Immediate read failed to see it, treasury 2000.
AI-only trade proposal from Aedui to Carnutes under an emulated attitude rule also returned
an immediate false negative, then appeared in both factions' trading_with on fresh read.
Changed queued dispatch reporting. A timer verified delivery of 1 Youths + 2 Slingers (5 to 8)
and requested treasury_mod -880. Aedui still had 2000 on both readers, human 4000.
Do not count billing as verified. This save state is the start of the multi-faction block.

## 2026-12-22 10:56–11:01 — Two rivals and cost isolation

luna2 (Codex gpt-6-luna low). Arverni observer at peace, Aedui and Sequani, T1 through T5,
readback T6. 10/10 releases executed, average hold 4.81 s. 33 valid orders, 1 transfer
rejected by validation. Writer accepted 27 recruits, refused 3 Aedui T1 recruits because
the manual probe had consumed all three slots, and failed 3 proposals. Army 251 grew
8/8/11/14/17/20 and 319 grew 4/7/10/13/16/19. Final treasuries 3713/4166. T3 early
grant timers saw 0/3 for both despite the next snapshot confirming +3. Added delayed
retries and hid exhausted pools. Watcher joined, one writer, no pending commands.

T6 probe on Sequani 319 grew 19 to 20 with Cel_Levy_Freemen. Timer verified one delivery,
but treasury remained 4166 after requesting -210. Independent live treasury_mod test
added 100 to Aedui (3713 to 3813), ignored -100 for Sequani (4166 to 4166). Human 10943.
Replaced the failed debit with a session-only recruitment budget, explicitly distinct
from engine cash. Probe of create_force at Helvetii home coordinates with one levy created
624 (Oathsworn + levy, 3314 unchanged). Empty list for Carnutes did not add an army.
Writer raise_army in Lutetia created Carnutes 626 (Spear Nobles and Levy Freemen).
Force probe before 1/2, after 2/2, AI budget 3840 to 3630, engine 3840. No specific
general selection or separate general fee. Explicit initial roster forwarding was added
to writer source after boot and is not verified in this session.

## 2026-12-22 11:01–11:06 — Three-rival short runs, popup and movement fixes

Same PID 15160. Luna low, directed movement, native construction. All three interrupted
runs joined and reported one writer, pending_count 0. No full block claimed for these.
- luna3 T6: Aedui, Carnutes, Sequani released, 3 valid proposals failed, 1 staging
  order rejected without terrain map. Observer read T7. Plain Peace Negotiated event
  had button_accept in hover state. Stopped on apparent choice, Windows temporary
  last-message.txt cleanup also reported WinError 32. Allowed hover for event buttons,
  dismissed Peace Negotiated and Mission Issued, no remaining choice.
- luna4 T7: missing active_stance no longer blocks all movement. Allow engine-routed
  staging without a terrain map. 3 releases, 8 valid, 0 validation rejects. Two long
  moves and two attacks did not take the cities. Both join_garrison calls targeted
  towns still occupied on T8. Competing observer and writer diplomacy handlers caused
  a missing offers_list_panel. Writer log confirmed decline and reply acknowledgement.
  T8 verified after stopping. Assigned negotiation replies to watcher while active.
- luna5 T8: 3 releases, 7 valid, 0 rejected. Short approaches moved 269 from (182,492)
  to (186,501), 319 from (245,493) to (253,498) exactly on T9 readback. 626 and 589
  were now inside their towns, but delayed T7 joins cannot be distinguished from native
  movement. A T9 diplomacy reply after declining interrupted the next hold. Acknowledged
  button_set3 via Lua, verified observer T10. Added bounded follow-up responses to watcher.

## 2026-12-22 11:06-11:10 - Three rivals, complete five-turn block

PID 15160, python -u bridge/watch_block.py luna6 rom_aedui rom_sequani rom_carnutes
--prior research/rome2/dumps/luna5. Codex gpt-6-luna low T10-14, Arverni T15 readback.
15/15 releases executed, mean hold 8.80 s. 49 valid orders and one validation rejection.
Top-level writer acknowledgements included 14 moves, 13 stances, 7 recruits, 3 attacks
and 2 joins. Four proposals failed. T11 to T12 confirmed exact moves of Carnutes 269
(189,522) to (194,530) and Sequani 319 (248,494) to (252,503). T10/12/14 attacks
by 269 on Nemetocenna (202,540) neither took the city nor established a siege.
T14 position (191,520). Added short approaches for attacks beyond 18 tiles and blocked
occupied joins after this block. Only regression-tested those two changes offline.
Watcher declined T10 diplomacy and acknowledged reply via button_accept. Dismissed
Votive Offering T12 and Mission Failed! T13 via Lua. T15 treasury Aedui 9290,
Carnutes 3656, Sequani 6600. Worker joined, one writer hook and zero pending commands.

## 2026-12-22 - T15 isolated probes and teardown

Launcher --check passed on main_rome, Arverni and the three rivals, Codex Luna low.
No interactive F9 test. Reader returned 271 DB units and 9 Aedui attitudes.
After reload_native the treaty query returned alliance with Carnutes and five candidate
AI trade neighbours (Artebartes, Massilia, Pictones, Sequani and Treverii). Aedui
propose_deal trade with Treverii (+4) accepted by emulated rule, both trading_with
lists confirmed. In this disposable session only, forced Helvetii war with Arverni
brought Nori and Raeti against Arverni and Pictones and Suebi against Helvetii.
Writer peace offer queued. Declining through peace_offers preserved war. Accepting a
second offer cleared bilateral war on both sides and left other wars intact. Both
consumed IDs refused replay. Added sequence to IDs afterwards. Hot-reloaded probe_siege
on 269 and rom_belgica_silva_carbonaria both returned has_siege=false.
Carnutes 626 was inside Lutetia at (182,492) on the player turn with movement_percent 0. The meaning of that field is uncertain.
Writer leave_garrison to (181,493) acknowledged but unchanged after a second. Follow-up
join_garrison also unchanged, already inside. This does not verify a successful entry.
Terminated only launcher PID 15160 after checking last_launch.json and disposable save.
Restored 8 files from backups/20261222_105401 and matched every manifest SHA-256.

## 2026-12-22 14:22-14:28 - Script-only treasury charges and luna7

Pack changed to include non-random incidents and negative TREASURY payload rows per
stock land unit price. Local input data_rome2.pack, incidents v3 and payloads v1.
Recovery PID 24060 exited cleanly. Backup 20261222_142336, disposable Arverni_test,
PID 17552. Triggering the 210 event lowered rom_aedui cash 2000 to 1790, twice
more in one callback 1790 to 1370. Arverni 4000, Sequani and Carnutes 2000 unchanged.
Installed loose Lua, reload_native. T1 Aedui 251 gained two Cel_Slingers and one
Cel_Youths (4 to 7, treasury 1370 to 490). Timer charged 880. Fourth recruit refused,
unchanged. Explicit raise_army at Lutetia created Carnutes 572 with Spear Nobles,
one Levy Freemen and one Slingers, 2000 to 1510. No duplicates. Arverni still 4000.

python -u bridge/watch_block.py luna7 rom_aedui rom_sequani
Codex gpt-6-luna low T1-5 to Arverni T6, joined, one writer, pending 0. 10/10
executed releases, mean hold 5.53 s. 49 valid, 0 validation rejects. 5 proposal
ACKs, 14 failures. T6 Aedui traded with Carnutes and Treverii, Sequani with Helvetii,
Treverii and Nervii. T5 Mission Issued dismissed. No offensive movement claimed.
26 recruit ACKs. Army 251 counted 7/7/10/12/15/18, 319 counted 4/7/10/13/16/19.
Eight deliveries of three units each charged 7 x 630 + 920 = 5330. Aedui T3 two
levies appeared by T4 but the timer saw 0/2 and charged zero, short by 420.
All retries occurred within the same clock second. Increased the reconciliation
window to six wall seconds with a 60-timer cap. Filtered unsupported model examples.
T6 after reload_native, Carnutes 269 inside Lutetia with movement_percent 100 acknowledged
leave_garrison to (186,501) but stayed (182,492) on observer turn after 1 second.

## 2026-12-22 14:28-14:31 - luna8 follow-up

python -u bridge/watch_block.py luna8 rom_aedui rom_sequani --prior research/rome2/dumps/luna7
Same game and settings, new prompts and reconciliation window. T6-10 to T11.
10/10 releases, 8.00 s mean, 33 valid, 3 rejected. Joined, 1 writer, pending 0.
T6 251 added 2 for 640 (18 to 20). T10 589 added 3 for 630 (1 to 4).
All 5 charged, no proof of a deliberately late delivery. Five refused proposals.
T6 Sequani 319 exited to (253,498), T7 Aedui 251 exited to (208,462), both exactly.
T7 join_garrison 589 from (248,494) outside to (245,493) inside at T8. 319 missed
(261,503), retried, ended near home. T8 blocked reentry by 319 due to 589 and
rejected dependent rally. T9 Peace Negotiated and T10 Mission Issued dismissed.
T9 diplomacy decline and reply acknowledgement logged by writer.
T9 Aedui declared war on the disposable observer and issued attacks T9 and T10.
T10 support rejected at distance 13.6, later attack issued. T11 Gergovia still
Arverni, no siege. T11 Arverni wars Aedui and Carnutes, Aedui wars Arverni and
Pictones. T9-10 invalid as a peaceful baseline. Enabled the observer-only validation
guard in watch_block and recheck peace after each round, untested live. No restriction
on real player campaigns. Corrected earlier movement_percent interpretation.
Stopped verified disposable PID 17552. Restored all 8 files in 20261222_142336,
sha256_ok=True. No final save export.

## 2026-12-22 14:41-14:46 - Windows desktop release tests

Built the WebView launcher and Uninstall.exe with Python 3.12, PyInstaller 6.22.3
and pywebview 6.2.1. Invoked the actual windowed executable with --worker over
piped JSON lines, isolated ROME2_AI_DATA_DIR under research/rome2/dumps/frozen smoke.
The install command completed and returned preflight and idle. The first external
test harness timed out because it expected a phase event instead of session.
Fixed the harness. No GUI, screenshot or mouse interaction.

Rome Cesar in Gaul.save launched as a disposable copy using PID 16348. The pack
core loaded, then the process exited before FirstTickAfterWorldCreated. The worker
reported the failure and returned idle. Earlier runs also failed without this pack.
Restored 20261222_144301 with all 8 hashes matching. No claim of live DLC support.

Arverni_test.save PID 23248 backup 20261222_144442. Frozen worker started and
read main_rome, Arverni, 115 factions. Armed rom_aedui at T1, then stop confirmed
release. Attach reused the campaign ID. A local chat test from Arverni to the Aedui
appeared in chat_history. Stopped before a model reply. Both hook checks showed
one writer and zero pending. Terminated only the disposable PID. First restoration
matched all seven saves, but preferences.script.txt differed. Repeated restoration
after the process exited and all eight SHA-256 hashes matched. Added verification
and retries, and moved backup before launcher recovery.

## 2026-12-22 14:48-14:52 - Extracted ZIP campaign block

Rebuilt after changing pack core to save the campaign ID and generating prices for
all stock land records. ZIP integrity and exclusions passed. Extracted into a path
with spaces outside the build folder. Packaged worker install, preflight and launch
of Arverni_test succeeded, PID 10140, backup 20261222_144805. LoadingGame found
no previous ID, campaign slot created. Saw SavingGame callbacks in hello.txt on
all five turns. This verifies callback dispatch only. A reload is still needed
to prove persistence. Start armed Aedui and stopped with release confirmed.

Reattached with Codex gpt-6-luna low to play rom_aedui T1-5. Disposable observer
peace verified. 5/5 released, 19 valid, 0 validation rejects, held seconds
7.52/4.67/5.38/4.89/5.59. T6 player readback. Aedui 251 counted 4/7/10/13/15/18
and treasury 2000/3907/3265/4352/2928/3029. Trade with Carnutes and Treverii
present from T2. No territorial expansion. Billing failed to keep up. T2 and T5
charged 700 and 1020. T1, T3 and T4 saw zero at the last retry despite eight
deliveries confirmed in the snapshots. Stopped and released, one writer, pending 0.

Switched to independent heartbeat and faction change checks via --lua-only plus
reload_native. Pack still current. T6 targeted Carnutes 269 levy 19 to 20, real
treasury 4443 to 4233. Arverni 10943 and Sequani 3804 unchanged. Evidence in
ignored frozen smoke/smoke.jsonl, block.stderr, block_1.json to block_6.json.

### 2026-12-22 14:53–14:56 — Treverii and the delivery deadline

Reattached packaged worker to PID 10140, Arverni observer T6, 114 factions.
Luna low released Treverii T6–9, valid orders 4/1/1/2, zero rejects.
T6 323 had 12 units and T7–10 had 20. The increase includes native activity.
Cannot isolate the three grants. The log closed billing at 0/3 and charged 0
in the same second. Treasury T6–10 was 4760/5848/6790/7792/6719.
T11 no Treverii in faction list, Nervii owned Arduenna Silva. Stopped on
missing T10 report, 4/5 only. One writer and no pending commands.
See frozen smoke/next_6.json through next_11.json.

In a live Lua probe t=os.time() and t+6 both returned 1797947776 and compared
equal. Replaced that deadline with heartbeat checks expiring after four faction
transitions or turn rollover. Applied --lua-only and reload_native successfully.

### 2026-12-22 14:57–15:01 — Windows 0.1.0, Iceni and cleanup

Used the extracted release worker, same disposable Arverni session, Codex
gpt-6-luna low. Iceni released T11–15 in 11.72/9.30/7.26/5.81/8.25 seconds.
Valid orders 5/4/4/2/1. One T15 move_army validation rejection. Observer
returned at T16. Test observer dismissed Mission Failed!, Votive Offering and
Subject Gains Notoriety. See frozen smoke/final_11.json through final_16.json,
final.stderr and smoke.jsonl. Native terrain map probe still unsupported.

102 units 5/8/11/14/14/14. T11–13 each logged delivered 3/3, cost 890,
charged 890. Treasury 4506/2827/3857/4149/3061/4136 includes other spending
and income. Dumnonii trade appeared T12 and persisted. T14–16 102 moved
(167,566) to (161,574) to (155,582). 103 moved from (102,564) T11 to
(120,600) T15 and stayed there T16. No change in Iceni regions. Attack
dispatch does not establish capture. Worker exited 0 after release, debug_hooks
one writer, pending 0.

Closed disposable PID 10140. Restored 20261222_144805. First hash check passed,
later preferences.script.txt differed. Restored again after process shutdown
settled and verified all eight backed up files by SHA-256 on delayed rechecks.
Packaged worker removed the pack and mod list, preflight failed the bridge check
as expected, reinstall restored it and passed. Installed again in normal mode,
config.lua now uses %LOCALAPPDATA%/ROME II LLM AI. Use --install for source mode.
Standalone uninstaller GUI and actual F9 keypress untested.

ZIP CRC passed. Embedded rome2_native.lua, llm_bridge.lua and app.js matched
source bytes. ZIP SHA-256 f6511ec737f933b26bed9a0039654944932924404e0325090c28939871f04e0c.
118 targeted tests passed (11 runtime, 59 launcher, 16 web, 32 faction AI).
JavaScript syntax passed. Offline DB coverage across seven campaigns does
not verify live DLC compatibility.

### 2026-12-22 15:09–15:32 and 19:53–19:58 — fresh Caesar in Gaul

Tested game_startup_mode campaign main_gaul gaul_rome with our mod list,
using the launcher's backup and clean-exit recovery and substituting the command
in a local test harness. No existing save loaded. PID 6512, backup 20261222_150934.
The first 95 s wait expired at UICreated. FirstTick actually arrived 15:12:02.
The reader recorded main_gaul, gaul_rome, T1 player turn and 47 factions.
The process was gone at resumption after quota interruption. Only preferences
differed. Restored and checked all eight backed up files by SHA-256.

After --lua-only, relaunched the fresh campaign with a 260 s timeout. PID 21992,
backup 20261222_195350. FirstTick 19:55:17 and heartbeat. T1 player snapshot.
AI gift 200 via propose_deal from gaul_arverni to gaul_aedui. Readback 2000 to
1800 and 1000 to 1200, Rome and Suebi unchanged at 2000. Installed loose Lua and
reload_native. probe_slot reported barb_artisan_1 in gaul_gergovia_nemossos
slot 1 before and after repair_building. Writer reported engine rejection.
No health getter or evidence of repair. Keep this out of planner choices.

Attached source worker with Codex gpt-6-luna low to gaul_arverni. Test observer
gaul_rome made peace with Helvetii (read back) and dismissed Objective Issued.
Released T1–5, 5/5, 24 valid, one rejected rally_with T4. Times 5.11/4.89/7.52/
10.66/12.38 s. T6 player readback. Arverni treasury 1800/2661/3061/4480/5899/4749.
126 delivered 2/2 for 700, 3/3 for 980, counts 8 T2 and 11 T3. Trade with
Allobroges by T2. Some proposals failed on T1, T2 and T4. No region gained.
T3–6 general 10 moved (237,130) to (235,122), (238,131), (233,123).
126 moved (237,135), (232,126), (236,132), (235,122). Stuck-move retries
on T3–5. Terrain probe still unsupported. Released, 1 writer, pending 0.

T6 targeted paid trade Arverni to Aedui, 500. Read reciprocal trade,
4749 to 4249 and 3146 to 3646. Rome 11030 unchanged. Closed PID 21992,
restored all eight files, SHA-256 matched including delayed check.
Evidence in ignored frozen smoke/gaul.jsonl, gaul.stderr, gaul_1.json
through gaul_6.json and paid_t6.json.

### 2026-12-22 20:00–20:06 — packaged Imperator Augustus

Built 0.1.1 using Python 3.12 and PyInstaller. Archive CRC passed, extracted
under a path with spaces. Embedded reader, writer, JavaScript, bridge core and
native Lua matched source. SHA-256 of both the release and delivered ZIP
6e495eced17f88f91f85a2a1738a54c06cb7c72e9656f49ac4507832a7f3ba22.

Extracted worker installed bridge and started New - Imperator Augustus
(Octavian), PID 20512, backup 20261222_200015. No input save. Verified
main_emperor and emp_octavian, 75 factions, 187 regions. Codex gpt-6-luna
low, emp_antony, five releases and observer T6. Valid 15/12/14/15/10,
3 rejected recruit orders T2. Held 12.05/16.20/16.94/19.76/13.17 s.
Treasury 5000/11925/14923/19564/22332/22119. Added trade with Cappadocia
and Judea T2, Nabatea T3 and Thrace T4. Proposals failed on T4 and T5.
Lost Thapsacus to Parthia by T3, still Parthian at T6. No observed siege
for Antony at checkpoints. T3 and T4 triggered stuck_move. Pompey at war
with Octavian on T6. No claim that attack acknowledgements succeeded.

Delivery logs confirmed 12/9/6/6/3 recruits billed 7200 total. T1–6 force
counts for 12 were 6/9/9/8/7/7, 13 had 8/11/14/17/20/20, 18 had
5/8/11/14/17/20 and 20 had 7/10/13/13/13/13. Frozen worker exited 0.
After stop, tested the Python court resolver and live packaged Lua writer
directly with two targeted trade requests from Antony to Scordisci. Real
Codex Luna low declined 200, no trade, balances 22119 and 7008 unchanged.
Accepted 1000, reciprocal trade, balances 21119 and 8008. Human 35734
unchanged throughout. Probe inputs were supplied by the harness. No native
engine offer interception or spontaneous two-watcher exchange verified.

One writer, pending 0. Closed PID 20512. Restored eight files and verified
SHA-256 again after packaged worker install to normal LocalAppData, preflight
bridge passed. Evidence in frozen smoke/aug.jsonl, aug.stderr, aug_1.json
through aug_6.json, aug_after_offer.json and aug_after_counter.json.

150 targeted checks passed including 15 runtime, 59 launcher, 16 web, 32
faction AI, 12 campaign slots, 9 construction mode, 4 staging and 3 VM reset.
Updated stale fixture assumptions for native construction and short approach
staging. node --check passed. Additional legacy test_universal_bridge.py
and test_state_writer.py combined 15 passed, 10 failed or errored and 42
skipped. These still expect ATTILA DLL installation, TWASE and ATTILA
preflight diagnostics. No ATTILA DLL was built or installed.

## 2026-12-22 – ROME II x86 health readback

Source installation, disposable Arverni_test, backup 20261222_201937, PID 23232.
The Gaul region lookup was invalid in main_rome. Retried in rom_celtica_lugdunensis.
Loaded the SHA-256 gated x86 module through package.loadlib. Aedui slot 1
barb_craftsmen_1 read 100, then 57 after controlled damage, then 100 after
repair_building. Slot 0 stayed 100. Old cached writer returned error despite
the verified change. New verification code requires a fresh writer. This uses
instant repair without a cost. No paid project verified.

### Paid projects and native1

Luna Low native1 rom_aedui completed T1–5, observer T6, one writer and zero
pending. 15/15 recruits delivered and billed 740/850/920/960/630. Trade
requests failed on T1,2,4,5. Tempfile cleanup logged WinError 32 after
completion. In the same game at T6 the DLL queried actual site choices.
Controlled 57 percent damage to barb_craftsmen_salt_2, paid repair created
project 680, treasury 3045 to 2365. Empty slot 2 offered six choices,
barb_agriculture_1 project 700, balance 1665. Both projects confirmed in
a second native query. native2 turn_008.json contains barb_agriculture_1.
Held Carnutes construction used synthetic slot names with valid indices,
rejected in the previously booted writer. Give explicit indices priority.

### native2 and native army orders

Same PID. Luna Low Aedui and Carnutes completed T6–10, observer T11,
one writer, pending zero. Carnutes T10 attack acknowledged but Silva
Carbonaria still owned by Artebartes and not besieged. T11 DLL read Aedui
salt and farm health 100, another project on the farm site costing 2000.
After native reload, direct writer probes followed by independent reader
snapshots showed Rome general 1 Hastati 40 + 25 merged to 65, 4 to 3
cards. Suebi 104 to 105 two Ger_Club_Levy transfers, 12 to 10 and 2 to 4
with matching receiving keys. Disbanded one at index 1 in 105, 4 to 3,
general and youths retained. Native2 involved Lua simulated panel actions
in the observer harness. No physical input. 24 runtime and construction
tests passed via unittest with tests on PYTHONPATH.

### Siege, fresh Gaul and field recruitment

T11 Epirus 125 and Liguria 298 had active sieges. Initial probe incorrectly
read a pointer as completed count. Corrected to manager +0x38 before orders.
Both 2 turns, 3 complete, queues 5/1. Liguria auto equipment queue 1 to 2,
maintain retained siege state 12. Assault changed state to 1, independent
reader observed active siege encounter 298 vs 293 at rom_cisalpina_insubria.
No battle orders. After forced close the first restore raced process shutdown.
Disposable Rome Cesar in Gaul.save PID 16012 exited before FirstTick as in
earlier runs. Restored backups 20261222_203346 then 20261222_201937.

Fresh main_gaul gaul_rome, PID 18280, backup 20261222_203507. Arverni 10
outside town, four native options, flags 16384 then 0 after muster.
Cel_Warriors native province queue 0 to 1, 2000 to 1685. gaulnative
observer files T1/T2/T3 force size 9/9/10, Warriors 2/2/3. Two Luna Low
courts completed 10 releases over T1–5. T3 Suebi settlement attack via
garrison interface, T4 Vesontio owner gaul_suebi. Arverni storage upgrade
visible T4. Multiple construction projects started. Watcher skipped queued
recruits for missing muster readback. Added native stance getter for next
session. Some trade requests failed. Live candidate lists included six
Arverni choices at 425. Final observer timed out during diplomacy panel
inspection with competing bridge probes. Declined Allobroges alliance
and Ruteni pact via test harness, each demanding 1800. Observer T6
confirmed. Game closed by resumption. Restored eight files from 203507.

103 runtime, construction, launcher, web and staging tests passed. A prior
253-test run including legacy faction tests had 2 failures and 10 errors.

### 2026-12-23 • Augustus (backup 105349), emp_antony
First two generated appointments returned nil without changing army or funds.
Instrumented the native call. Generated candidate 0 replaced 18 with 406
(five units, 5000 to 4450). Existing candidate 11 replaced 12 but cost
zero instead of 575. Added the engine command debit when the creator
leaves treasury unchanged. Existing candidate 16 replaced 20 (seven units,
4450 to 3875), then generated candidate 0 replaced 11 with 410 (six units,
3875 to 3300). Independently re-read all four forces including leader 13.
Luna Low queued six recruits and started construction on T1.

### 2026-12-23 • augnative, five Augustus turns and native negotiations
Luna Low 5/5, observer T6. T1 through T5 queued 6, 6, 9, 6, 6.
Forces 410/13/406/16 respectively had 6/8/5/7 units T1, 6/8/5/7 T2
(muster on 410,13,16), 8/11/5/8 T3, 11/14/5/8 T4, 11/17/8/11 T5 and
11/20/11/11 T6. Net +27 with final orders still pending. Some movement
required replanning. Pre-native deals failed T1 and T5. Observer harness
declined Helvetii and Belgae trade demands (1120 and 560).

After T6 on the disposable campaign, subscribed to negotiation close.
Payment term 7 alone failed. Term 6 supports gifts. Positive amounts
were demands. AI declined Palmyra peace and a demand of 101 from Egypt.
With test court acceptance Egypt paid 101, Palmyra paid 500 and went
from war to peace. Reversed the direction, Egypt accepted a gift of 101
(19435 to 19334 and 6967 to 7068). Thrace declined unpaid trade, accepted
trade with 1000 (19334 to 18334 and 3724 to 4724 with trade flag true).
Court acceptance verified non-aggression pact, defensive then military
alliance via treaty_details. Access failed and remains disabled.
Writer gift of 123 to Egypt confirmed by balances and listener JSON
for emp_egypt containing emp_antony, payments, offer_gold 123 and accepted.
Stopped listener, closed test process, restored backup 105349 and
compared all eight files to 20261222_201937 with zero mismatches.
Native offers are reported after settlement. Stock AI retains the original
decision for spontaneous proposals. Added the field attack command path
using CCQ_CHARACTER_ATTACK, pending live engagement evidence.

### 2026-12-23 • granddip, field attacks and court deferral
Disposable Arverni backup 110514. Luna Low 10/10 releases with Aedui
and Carnutes. Observer T6 and zero pending commands. T1 Aedui proposed
trade and Carnutes accepted by court decision. T4 native Namnetes peace
with 330 forwarded into Carnutes briefing, which reflected the change.
T5 Treverii pact refusal reached Aedui. The initial listener observed
completed settlements only. Observer declined Pictones join-war request.

At T6 Parthava 623 moved from 837,296 to 827,283 toward Persia 625.
After release the game recorded Persia as attacker, Parthava as defender.
Declined Namnetes alliance demanding 1050 and Pictones demand of 420.
T7 Seleucid target 25 had moved away before hold. Released without attack.
Siraces 320 attacked Cimmeria 192 from a garrison. CharacterCompletedBattle
records land_normal attacker 320 and defender 192. Game resolved combat.
Restored 110514, verified 8 originals. Fixed medieval fixture assumptions
after 2 failures and 10 errors. 253 passed then 255 with new tests.
First 0.1.2 build passed ZIP CRC, four embedded payload comparisons and
six packaged install checks. Superseded by additional changes below.

Disposable Arverni backup 111454. Added reciprocal route checks from the
game trade action. Initial query called nonexistent is_null_interface.
Switched to world faction enumeration. Aedui had four eligible routes,
excluding Carnutes. Writer rejected 300 paid trade with Carnutes. Massilia
accepted, disappeared from candidates, both trade flags set, balances
2000 to 1700 and 4000 to 4300. Mutual access with Sequani was invisible
in treaty_details. Native relation durations -1 in both directions, also
confirmed writer access with Carnutes 0/0 to -1/-1. Aedui query listed both.
Rejected missing candidate 99999 and index 9 before creation. Raised Rome
army 2 in Latium with existing candidate 2 (Triarii, Leves, 4000 to 3325),
Carnutes generated index 0 in Lutetia (576, Spear Nobles, Levy Freemen,
2000 to 1465). Candidate pool and final fee may change at creation.

Added a scoped rival response for unsolicited AI offers. Aedui offered
Sequani 111 with watcher active. No payment (1700/2000), writer declined
and recipient queue showed deferred with 111. Disabled watcher, same gift
settled. Enabled Sequani again. Treverii received 111 and court-approved
Sequani received another 111. Verified Aedui 1367, Sequani 2222, Treverii
2111 and stopped listener. No human negotiations intercepted.

## 2026-12-23 | Native rival offers and building demolition

Grand Campaign courtdip, backup ending 111454. Luna Low completed 10/10
releases for Aedui and Carnutes (five each), T6 pending_count 0. T2
Pictones offered Carnutes 600 for peace. Deferred and still at war in
both T2 and T3 snapshots. T3 Carnutes join-war offer to Aedui and Namnetes
request for 100 for a pact with Carnutes reached the prompt. Carnutes
countered and verified a non-aggression pact with net -100. Stock outgoing
peace with Pictones changed war and balance (+500) at T4, triggering a
replan. Observer declined Namnetes alliance demanding 1520.

T6 Samnium secondary slot 2 rome_religious_1, demolition queued with
zero cost, 7082 before and after. Guarded primary, ownership and duplicate
orders. Observer declined Namnetes 1050, reached T7. Added missing Python
writer permission for dismantle_building. Game already closed at 15:31.
Restored 111454, all eight original files byte-identical.

v0.1.2 worker, backup 153241. ZIP CRC, EXE, embedded x86 module and Lua
matched. Installed, passed preflight, launched Arverni_test copy, armed
Aedui with native deferral, stopped and released with pending_count 0.
Writer executed dismantle_building at rom_italia_samnium:2. Independent
read showed construction in progress at cost 0. After observer peace with
Aedui and end turn, T2 slot empty and queue clear, olive and port intact.
256 offline tests passed including writer batching and isolated faction
failure. Lua parsed in 5.1. Separate experimental attempt to cancel the
Aedui/Carnutes alliance timed out and the process exited. Restored 153241,
eight original files matched again.

## 2026-12-23 | Established treaties and packaged build checks

Backup 153747, packaged worker, Arverni T1. Clean watch stop and release.
Both Aedui and Carnutes reported a military alliance, soft access, peace
and 2000 each. Sending the already active alliance to the negotiation term
builder in an experimental mode again timed out and exited the game even
with the negotiation listener off. Restored all eight original files and
compared contents. Do not retry that path. Cancellation is disabled.
Restricted the DLL to court and AI negotiation modes. Added bilateral Lua
checks against stale terms plus a Python rejection for cancellation orders.
Mutual access requires both directions to start at zero.

Rebuilt v0.1.2 ZIP, 31296529 bytes, SHA-256
b5ca8f3c584d7a97b05baef401907b6c9e870fb615c27afac58ea09577634c67.
CRC, packaged executable, embedded module and three Lua inputs verified.

Final packaged run 154052. Armed and released Aedui. The Lua adapter rejected
an already active Carnutes alliance, confirmed unchanged on both sides.
Aedui paid Sequani 123 for access. Both directions changed from 0 to -1.
Replay returned already active. Final balances 1877, 2000, 2123 for Aedui,
Carnutes, Sequani respectively. Closed only the disposable game, restored
154052, eight original files identical. Reinstalled packaged bridge with
normal application paths, all six worker checks passed. 256 offline tests
passed in 65.433 seconds. Lua 5.1 compile passed.

## 2026-12-23 | Fresh Rome and two-term negotiations

Started clean at e0ebff1. New hashes and copies of seven saves, preferences
and launcher moddata. Grand Campaign, human Rome, backup 161207. Baseline
watcher Luna Low 10/10 T1–5, one objective dismissed and war notice handled.
Aedui 251 and Carnutes 269 grew from 4/4 to 15/14 units by T6.
T4 Carnutes received a deferred offer. Observer made peace to avoid battles.
Unhook succeeded, one writer, pending_count 0 on T6.

Reloaded the rebuilt module after watcher shutdown. Direct writer test,
Aedui / Massilia, both at peace, no trade or pact, 1385 / 3870. Refusal
preserved that state. Court approval of pact + trade + 123 set both flags
on both sides and balances 1262 / 3993. Replay failed already active and
left all four readbacks unchanged. Restored nine baseline hashes after exit.

ATTILA Venice T27 vs Milan uses cm.force_break_* before war. No matching
calls in the ROME II interface inventory. CCQ proposal names do not prove a
safe bilateral cancellation call. Did not dispatch an active treaty. Block
dependent declarations too. ATTILA locks outgoing offers and handles live
requests. ROME II currently defers them and allows stock outgoing offers.
ATTILA terrain provides routing and embarkation. ROME II returned unsupported
repeatedly during this run. ATTILA finance reads recurring income and expenses,
which tax_income alone cannot supply. Its checkpoint is an opt-in fixed Aksum
experiment, outside the rival gameplay loop. Save persistence still matters.

## 2026-12-23 | Gaul, movement and delivery accounting

Fresh main_gaul backup 161709, Luna Low Arverni and Suebi 12/12 to T7.
The test harness dismissed an Allobroges war notice after the writer
could not find a decline button. Observer made peace. Suebi 128 went
from (403,266) T2 to (363,238) T7, still short of Vesontio. Several
move acknowledgements led to stuck_move replans. Native listener stopped,
one writer, pending_count 0. Python reported WinError 32 removing a Codex
temporary output after completion. Avoid launching a next-rotation strategic
review at the end of bounded blocks.

Direct T7 writer probes on 128, 12 cards, 1583 gold, movement_percent
100 throughout. March then default matched. Camp, ambush and land raid
acknowledged but remained default. Require writer readback and disable
ATTILA action-point restoration on this path. Restored all nine hashes.

Stock pathfinding.ppd v1 has an indexed region list followed by dimensions
and eight bytes per tile. Static class zero matched 173/173 Rome, 52/52
Gaul and 187/187 Augustus settlement coordinates. Read stock classes into
the Python terrain grid, leaving unknown ground types unset. Augustus T1
Antony prompt included a tactical legend. This does not implement ground
types, climate or live edge barriers. Lua 5.1 simulated split delivery over
ten phase callbacks, ledger serialization and late completion on the next
turn. Two units charged once each. No charge for foreign or expired rows.

First broad offline run had seven legacy errors/failures due to missing
ATTILA test DLL. Direct x86 compilation in this checkout, no batch file.
Second run 322 tests, one absent fixture skipped and one ATTILA real-root
dry-run refusal for an unrecognized installed DLL. Left ATTILA untouched.

## 2026-12-23 | Augustus, terrain-enabled watcher and build

Fresh Imperator Augustus backup 162348. Antony and Egypt 12/12 Luna Low
T1–6. On T3 Egypt ordered 62 against Nasamones at Ammonium. T4 Egypt
owned it with 62 inside. T5 army outside at 451,177. T6 attacked Augila,
T7 both Egyptian, 62 at Augila. Antony 20 targeted Galatia 415 but only
moved 532,335 to 542,341 while 415 withdrew. No matching engagement
found. One native recruit rejected in each of Antony T1 and T2.
Observer declined Helvetii trade demanding 1980. Stopped, one writer and
zero pending on T7. After reload of loose Lua, prepared Egypt regional
tax income 3530 matched the sum of the native reader's separate region
values. Pool for 62 included Egyptian Infantry 176 and Slingers 238.
No total recurring revenue or spending estimate. All nine hashes restored.

v0.1.3 build, 306 targeted tests passed. ZIP CRC, EXE, x86 module, reader,
writer, handlers, core and adapter compared. 31300127 bytes, SHA-256
3e084b4db9b336ac45c60a3cd90b1f5eb58393ec87e502bea2687c8c09f03824.

## 2026-12-23 | Isolated DEI smoke test and evening handoff

Backup 163115. CA launcher order 10/11/12 inactive for all three Workshop
items. Local manifests by Steam item ID, in test order:

- 362473569, part1, 6748315868150535396
- 1405475000, part9, 3000143466695280584
- 1405479496, part10, 3583316215039463625

No pack dependency entries or overlapping all_scripted.lua / llm_bridge.lua.
No reliable semantic version in launcher metadata. A separate command-line
list used add_working_directory for each Workshop directory, the three mod
filenames in order, then llm_bridge_rome2.pack. Separate profile and
native_recruitment_only=true. Fresh main_rome, human rom_rome, no save
input. First tick and heartbeat. 126 factions, 187 regions. rom_aedui
20000 at emp_gallia_bibracte. Primary dei_main_city_BIBRACTE_1_barb
and rom_BARBARIAN_artisans_major_1 both 100 health. General 338 four
cards including cel_car_elite_spearmen_aedui, garrison 486 fourteen.
One writer, pending_count 0. No watcher or order test under DEI.
Population script files present. Manpower enforcement, native costs,
caps, diplomacy, releases and persistence unverified.

At evening wrap-up request the DEI process had already exited. No game
running. Removed only the test list after exact content check. Reinstalled
normal packaged bridge via v0.1.3 worker. All six preflight checks passed.
Confirmed config points at normal LocalAppData. Seven saves and preferences
matched fresh baseline. CA launcher moddata had seven changed active flags
for ATTILA dated 19:41. ROME II records and order unchanged. Preserved
the newer ATTILA choices. No packaged campaign launch or reload before stop.

## 2026-12-24: packaged reload, treaty cancellation, stance fix, universal mods

Test driver uses an isolated ROME2_AI_DATA_DIR. Baseline SHA-256 of saves,
preferences and CA launcher metadata taken before the first launch.

**Packaged v0.1.3 campaign (finished).** Release ZIP hash 3e084b4d...f03824.
Extracted EXE worker: install, preflight 6/6, fresh Grand Campaign, human
rom_rome, rivals rom_aedui and rom_carnutes on Luna Low. T1 and T2: four
holds, four releases, stop, pending_count 0. Saved at T3 with the new
autosave command. Closed the process, relaunched that save through the same
EXE. State before and after: 115 factions and 173 regions, equal in
ownership, armies, rosters, treasuries and treaties. Only trade_value (12
factions) and region wealth (61) differed, both recomputed by the engine.
Court found by the campaign ID in the save (a6ae1f599cdf4b61).

**Treaty cancellation (works).** The engine lapses treaties by direct calls
on the diplomacy manager: pact 896AE0, defensive 895DC0, military 895F70.
Found through the CCQ_DIPLOMACY_PROPOSE_BREAK_* handlers and the code where
an ally refuses a war. No negotiation is opened, so an active treaty never
reaches the term builder. Live at T3, both sides read back each time:

- Aedui/Treverii pact made, cancelled, repeat rejected.
- Aedui/Sequani defensive alliance cancelled through the generic alias.
- Aedui/Carnutes real military alliance from T1 cancelled, then war.
  Soft access turns stay until the war starts.
- Aedui/Sequani pact cancel and war in one bundle.
- Wrong kind, missing treaty and human canceller all rejected.
- Treasuries unchanged. Two more full turns with Haiku Low, no crash.

**Stance failures (fixed).** Every rival muster reported "unconfirmed" on
T1 to T4. force_character_force_into_stance is queued and lands a tick
later, so readback in the same action saw the old stance. The order had
worked. Rival stances now call the engine function 986230 directly, which
applies at once and returns the refusal code. With movement restored, muster,
march and default changed and read back on armies 434 and 560. Camp and
ambush were refused inside a settlement. Entering muster uses the movement
left, so leaving it the same turn is refused without movement.

**Mods.** ROME II rules were tied to a list of faction key prefixes, so
modded factions fell back to ATTILA rules. Now everything except the ATTILA
prefixes counts as ROME II. New `mods` profile setting: vanilla, the mods
enabled in the CA launcher (read only), or an explicit pack list. The bridge
pack is listed first and wraps the winning all_scripted.lua. Recruitment,
settlements and terrain are read from all active packs. Stock output is byte
identical to before. With the three DEI packs: 5104 units, 932 factions,
1011 buildings, no unreadable table. Scripted recruitment is off whenever a
mod is active.

Testing moved from Luna Low to Claude Haiku Low at the user's request.

**DEI campaign (isolated data folder, explicit pack list, fresh Grand Campaign).**
Haiku Low for rom_aedui and rom_carnutes, T1 to T3, four holds and releases,
pending_count 0. Native recruits charged at DEI prices (Axe Warriors 757,
Light Horse 1001, archers 310). Three trade agreements accepted, two refused
by the AI. Direct checks at T3: pact and defensive alliance made and
cancelled, muster set, leaving it refused after movement was used. Build
options come from the engine: 126 sampled slots, 13 idle slots with options,
the rest busy or locked. Saved at T3, closed, reloaded: 126 factions and 187
regions equal except trade_value (12) and wealth (65). Played T3 to T5 after
the reload, four more releases.

**Native army raising (new).** create_force ignored caps and was off with
mods. The stock AI's own path is now an export. DEI T5: rom_aedui 1/2 armies,
raised 731 at emp_gallia_bibracte for 600, then queued Cel_Bowmen 344 and
Cel_Levy_Freemen 531. Treasury 25459 to 23984, exact. Second raise refused.
rom_carnutes was already 2/2 because the stock AI raised 723 by itself.

**Stock outgoing offers.** The response hook now also declines offers the
stock AI sends for a watched rival, unless the bridge sent them.

**DEI T5 to T7, final native code.** Four more Haiku releases, pending_count 0.
Hook counter declined_outgoing reached 2, so stock AI offers from watched
rivals are declined live. The raised army 731 grew to 3 units.

**Recurring finance (new).** The engine's last economic summary gives income
and expenses, the same fields ATTILA sends. DEI T7 to T8 with no watcher:
Carnutes net 2398, treasury change 2398. Rome 1923 against 1882. Aedui 2790
against 3790. Arverni 2066 against -673. The differences were not traced;
the summary holds recurring items only, so one-off payments and spending
during the turn are outside it.

**Interrupted settlement grants (vanilla Rome T3, December 24).** A scratch
adapter used the fallback grant path and never billed. Aedui 251 and Carnutes
269 each received two Cel_Levy_Freemen, 210 each. Saved while unbilled, game
killed, save loaded with the real adapter. Each rival was charged 420 once
(3354 to 2934, 3218 to 2798). A second load of the same save gave the same
result. Unit counts stayed at 8 and 9. pending_count 0.

**Field stances.** Aedui 251 held on its own turn, moved from (214,470) to
(208,460). Camp, ambush, raid, march and default all read back. The army was
left in march and was gone on the next turn, so do not read this as advice.

**Movement left.** action_points_remaining_percent divides two integers before
multiplying by 100. It returns 0 at full movement, 100 for anything less, and
a wrapped number above full. action_points in the DLL reads both raw values.
The reader and writer now report the real percentage as movement_percent and
set movement_exact, which turns off ATTILA's distance estimate.

**Movement left, live.** Aedui 251 moved (214,470) to (210,462) and read 24
percent used, which fits ATTILA's figure of about 37 open tiles a turn.
Carnutes 269 covered 23 tiles in one order and read 100.

**Army creation failure paths (vanilla Rome T5, native raise).** Aedui had
5198 gold and 2/4 armies. Raised 602 for 325, queued Cel_Levy_Freemen for 189,
and a unit key that does not exist was refused without a charge (4684). A
second raise in the same region, a foreign candidate and candidate index 99
were refused, gold stayed 4684. Valid replacement 602 to 603 cost 350 (4334).
The old id was then rejected. The stock AI raised its own army 601 in the
same turn.

**City assault and garrison (vanilla Rome T7).** Aedui 251 (17 units, mostly
levies) left town with little movement left and was destroyed by Arverni 71
between turns. Arverni 71 then took up to 14 percent casualties per unit.
Held Arverni 71 on T7: moved from (215,454) to (215,465), 49 percent used,
then attacked Lugdunensis and was inside the same turn. Arverni owns it at
T8 with a new garrison commander 640. Aedui no longer exists. The strike on
field army 601 before that was inconclusive, the next order came too soon.

**Field attacks and sieges on held turns (vanilla Rome T9 to T12, no LLM).**
- Boii 86 (18 units) attacked Suebi 109 (7) in the field, moved from (341,559)
  to (345,574), used 33 percent. Suebi had one army and left the campaign.
- Macedon 595 (7 units) attacked Tylis 753 (1 unit). 595 was gone afterwards.
  The cause was not checked.
- Massagetae 131 took over a siege the stock AI had started: maintained on
  T10, assaulted on T11, owned Korasmia the same turn.
- Pergamon 235 assaulted Lydia on T10 and Ptolemaics 29 Cyrenaica on T12.
  Both cities changed owner.
- Etruscan 250 assaulted Latium, held by the player. The normal pre-battle
  panel opened and was autoresolved. Rome fell and the game played its movie
  (seen by the user). Campaign Lua does not tick during a movie, so the bridge
  was silent for about a minute and then continued by itself. Silence with
  Rome2.exe still running is not a crash.

**Two bugs found and fixed.**
- A successful assault was reported as "siege order unavailable", because the
  siege and pending battle objects are replaced inside the call. It now says
  the assault was started and leaves the outcome to the next readback.
- popup_battle_results could stay open. ROME II closes a panel without
  captives with button_dismiss, which was not in the list, and buttons in
  hidden containers claim to be visible. The writer now looks at buttons that
  are really on screen first. button_dismiss closed the panel by hand, the
  changed writer needs a new session.

**Movies.** The release step gave up after 10 seconds without an answer, which
is shorter than a movie. The watcher now keeps waiting for the same command
(up to 24 tries of 10 seconds) while the game is open and never sends it
again. Covered by a unit test, not yet seen live.

**Six-turn Rome run (source build, Haiku Low).** Aedui, Carnutes and Arverni,
T3 to T9 from the T3 save. 18 holds, 18 releases, all reports ok, pending_count
0. No battles between the three. One proposal was declined by the other AI.
Final armies: Arverni 18 and 19 units, Aedui 20, 7 and 4, Carnutes 20 and 7.

**Larger deals (T9, watcher stopped).** Aria and Sagartia: trade, military
access and pact with a 300 payment in one deal. Pergamon and Rhodes: access and
pact with 300. Treasuries exact, repeats refused as already active. Peace plus
trade, pact plus alliance and unknown terms are refused before the engine.
Several pairs had no trade route. Trade plus defensive alliance was only tried
on such pairs, so an alliance inside a package is still untested.

**Player consent for peace (T9 to T11).** War was forced for the test. A
declined offer kept the war, a replayed or invented id did nothing, a second
offer from the same rival was void after peace, an offer from T9 was refused on
T11. No gold moved. Bug found: the engine applies peace a moment later, so the
app reported "peace unconfirmed" on a successful answer. The app now asks again
for up to five seconds. Confirmed live in 1.7 seconds.

**Packaged v0.1.4, Caesar in Gaul (Haiku Low, fresh campaign).** Arverni,
Suebi and Nervii, T1 to T7, 18 holds and releases, all reports ok,
pending_count 0, 8 stock offers from watched rivals declined. Nervii took
Noviodunon on the model's own order and hold it (2 regions at T7).

**Packaged v0.1.4, Imperator Augustus, first try (failed).** Stopped on T1
after one release. Pompey attacked Lepidus and the game asked Octavian to join
or break the alliance. The scratch observer could not answer it, so the round
waited ten minutes. Players see the window and decide. Automatic diplomacy did
not know it either: ATTILA calls it ally_attacked, ROME II shows
events/event_ally_attacked. Added. The decline answer closed the real window.

**Packaged v0.1.4, Imperator Augustus, second try.** Antony, Lepidus and
Egypt, T1 to T5, 12 holds and releases, all reports ok. The round then waited
ten minutes on Octavian's own "Developmental Focus" dilemma, which the scratch
observer could not answer. Players choose there themselves. Automatic choice
looked for ATTILA's choice_button; ROME II names it dilemma_button. Both are
accepted now. Not confirmed on that window: loading the writer again in a
running game left the old copy answering. The app never reloads it that way,
so the fix needs a new game session to test.

**Packaged v0.1.4, Augustus reload.** Loaded the T4 autosave: same campaign id,
three rivals armed, T4 to T8, 10 holds and releases, all reports ok,
pending_count 0. The dilemma did not return, so its button fix is untested live.
Antony and Lepidus have no T4 report. ROME II writes auto_save.save as the
player ends the turn, so it loads inside the AI round (is_player_turn false)
and both moved before the watcher was armed, about three seconds after load.
They played one stock turn. A save made during the player's own turn is not
affected.

**Packaged v0.1.4 with DEI (three packs, isolated data folder).** Arverni,
Aedui and Carnutes from the T7 DEI save copy, which loaded inside round 6.
First try: one release ok, then the scratch observer clicked a battle results
window that had already closed and stopped. The game was fine. Attached the
packaged app to the same game: T7 to T12, 15 holds and releases, all reports
ok, pending_count 0. Orders were 47 recruits and 12 holds, no attacks or
buildings. A two-option dilemma opened on T9 and the automatic choice clicked
dilemma_button and closed it, so that fix is confirmed. DEI population was not
compared.

**Restored after testing.** Removed 13 llm_s1224 saves made by these tests and
put back auto_save.save. All nine baseline hashes match. The release build
installed the bridge with its default data folder, vanilla mods and native
recruitment for every faction. Installed Lua and DLL match the source.

## December 24, remaining ATTILA campaign features (Haiku Low, vanilla Rome)

**Stock diplomacy lock.** `force_diplomacy` stores 0 all, 1 offer only, 2
accept only, 3 nothing at relation+0x5c+4*term. The stock AI reads it before
wars, joined wars and offers. The watcher now locks its rivals' own offers and
wars. Carthage, Seleucids and Arverni: T8 to T12 in two runs, 13 and 12
releases, all reports ok. In the second run the bridge logged every
FactionLeaderDeclaresWar: 9 wars, none declared by a watched rival. Nabatea
and the Ptolemies attacked the Seleucids themselves. Wars ordered by a model
pass the lock. Stopping the watcher unlocks everything.

**The lock is saved with the game.** The writer keeps the locked list in the
save and clears it on the first tick. Loaded an autosave made under the lock
without a watcher: three factions cleared, all flags 0.

**First lock run stopped early.** `ui_dump` timed out. The game was fine: my
probe overwrote request.txt while the observer waited for its answer. The app
and the worker could do the same to each other. client.py now takes a lock file
per request. Four processes for eight seconds, no request lost.

**Ground types.** ROME II keeps ATTILA's campaign map objects at the same
offsets, except the type value at +0x10. 1016x720 tiles, 16 types. Compared with
the pack's routing classes: all 154,695 class 1 tiles are sea, 39,357 of 39,390
mountains are impassable. 115 land bridge tiles form nine crossings. Class 5 of
the pack marks the landings on both sides, which the router had treated as
blocked. Held Getae army 208 crossed the Danube bridge from 471,427 to exactly
475,412 with 53 percent movement left. An earlier order for Roman army 3 to a
blocked goal tile sent it to sea.

**Client states and satrapies.** `make_tributary` makes the target the
proposer's subject. The culture decides the kind and tribes cannot take any.
Carthage and Epirus (client state), Baktria and Parthia (satrapy), refusals,
repeats, and one client state after a reload, all read back on both sides.
First run with two Haiku courts: rejected, because the briefing never received
can_take_subjects (treaty fields were copied in four places). After the fix
Carthage proposed twice and Epirus refused twice for its own reasons. No model
has accepted yet. The accepted cases used a given consent.

**Alliance in a package.** Trade, access and defensive alliance with 100 gold
(Carthage, Arevaci), and the same with a military alliance (Macedon, Ardiaei).
Both sides, both treasuries.

**The player's offers.** The response hook used to leave offers from the player
to the stock AI. It now asks the rival's court over ATTILA's pipe and applies
the answer. Driven through the game's own diplomacy window by component clicks:
trade and pact refused, then accepted, payments in the right direction. Real
Haiku courts: Carthage refused trade, a pact and a demand (attitude -104),
Massilia accepted trade and a pact (+37). About 2.5 seconds each. The campaign
waits meanwhile, as in ATTILA. A demand for more than the rival owns was
accepted once by my test handler and left Ardiaei at -5423, so the hook now
sends the exact treasury and the court refuses. Payment by instalments is
refused as unverified, as in ATTILA. That case was not reached live because
the scripted click does not switch the window's payment buttons.

**Offers to the player.** `propose_deal` and `offer_peace` to the player open the
game's own window. Pact with 50 gold declined and accepted (Sparta), trade,
defensive alliance and 100 gold (Ardiaei), access and pact (Athens), peace
declined and accepted (Etruscans). While a window is open a second peace offer
goes to the app's list. The window uses term 17 for military access, not term 1
as between rivals. The first try with term 1 left an empty window. Haiku as the
Veneti proposed a pact in the AI round, automatic diplomacy accepted it, and
the next briefing listed it.

**Peace buttons of the app.** Clicked Accept and Decline in the real main window
by script. Decline kept the war, Accept ended it, and the card closed.

**Reader events.** Half of the 200-event window was a tax event nobody reads.
Removed.

## December 24, packaged v0.1.5 (Haiku Low)

**Caesar in Gaul, T7 to T9.** Stock lock and ground types active from the first
hold. 440x380 tiles, seven land bridge tiles in one crossing, every sea-class
tile is sea, no city on blocked ground. Seven releases ok, then the watcher
stopped with "state_reader timeout". The game had answered in 82 ms. The reader
remembered the file's stamp before opening it, so one sharing violation made it
ignore the finished answer for good. ATTILA's code has the same flaw. Fixed in
all three copies, with a test that failed before the fix.

**Imperator Augustus, T7 to T12.** 13 releases, all reports ok, clean exit. Nine
crossings, no city on blocked ground. A Lepidus order declared war on Numidia,
Antony ended the war with Palmyra. Antony and Lepidus have no T7 report,
because the autosave loaded inside round 7.

**Shroud and camera.** `reveal_shroud` failed because the adapter did not expose
cm.game_interface. After the fix 187 regions seen and visible. `set_camera` by
region failed on is_null_interface, which ROME II does not have. Changed to the
existing helper, by coordinates it already worked.

**Finance differences explained.** Logged every faction's treasury and engine
summary at each turn phase, Augustus T12 to T14 without a watcher. The summary
is a live projection of the next payday. Read at a faction's turn end, it equals
the change at its next turn start in 54 of 73 cases. The other cases were not
traced one by one. The DEI comparison had measured player turn to player turn,
which includes what the stock AI spends in its own turn.

**Divide et Impera, T11 to T16.** Arverni, Aedui and Carnutes, 15 releases, all
reports ok. Ground types match vanilla main_rome. DEI's population script
charges AI armies itself: it compares each army with the previous turn and takes
the men of every new unit from the region. Read from its live table: three units
the model recruited for Arverni on T11 cost Gergovia 525 men (3 x 175) at the
start of T12. Nothing in the bridge does or needs this.

**DEI, large rivals, T16 to T20.** Carthage, Ptolemies and Seleucids attached to
the same game, 12 releases, all reports ok. The Seleucid court started 8, 6 and
2 buildings. Its army 61 stormed Tyros on T18 and was destroyed (engine record:
attacker 61, decisive defeat). The first attach was refused by the preflight,
correctly, because my scratch probe had changed a deployed Lua file.

**Are the odds right?** They compare recruitment costs. Checked against 455 battles
recorded in these runs, with rosters from the turn before. Attackers of
garrisons won 53 of 63 at 1.5 to 2.5, 54 of 68 at 2.5 to 4, 39 of 74 between 0.5
and 1.5. In the field 52 of 56 above 1.5, 6 of 30 below 0.5. Some battles may be
counted twice, because several runs continue the same save. The reinforcement
radius (1.0) and zone of control (3.5) are identical in both games' data.

**F9 and chat.** Overlay code against the live game window: window found by
process, overlay above the game and focused, message sent, focus back to the
game on hide, hotkey registered and released. The key itself was not pressed.
Two Haiku courts answered chat through the packaged worker. Carthage named its
two wars correctly, 9.6 seconds.

**Autosave gap closed.** auto_save.save resumes inside the AI round, and the first
rivals used to play a stock turn before the watcher was ready. The app now
leaves a note before launch and the writer holds the round on the first tick.
Four tries on the Augustus autosave:
1. Hold only when it is not the player's turn. The first tick still says it is.
2. Deadline from os.time(). ROME II's Lua numbers are 32-bit floats, so adding 45
   seconds to it is lost in rounding and the hold ended at once.
3. os.clock(). Lepidus and Egypt held, Antony's turn start had already fired.
4. The first watched faction is frozen at its turn start and its events are
   repeated once the holds are armed. Antony, Lepidus and Egypt all played.
   Antony took Thapsacus and Lepidus took Cirta in that round.
Without a watcher the hold ends after 45 seconds.

**A real movie in a held turn.** register_instant_movie played a stock movie while
Lepidus was held (Augustus, packaged). First try failed: the script was silent
for 37 seconds, a war declaration timed out after 15 and the session ended. The
earlier movie wait only covered the release. Now every wait on the game (command
pickup, command result, both snapshot readers) lasts while the game runs and its
heartbeat is old, up to six minutes. Second try, rebuilt package: 19 seconds of
silence, Antony, Lepidus and Egypt all reported ok. The movie call was a scratch
probe and is not in the product.

**Final v0.1.5 package.** Augustus T7 to T8 with the movie, 6 releases. Rome T8 to T11,
Carthage, Seleucids and Massilia, 12 releases, three peace orders ended wars.
All reports ok, pending_count 0. A player-turn save loaded without a watcher: the
load hold ended by itself after 45 seconds and the turn ended normally.

**A model accepted client status.** Haiku Carthage proposed make_tributary with 500
gold, Haiku Epirus accepted, and the engine lists Epirus as Carthage's client.
Both test prompts leaned towards the deal.

**Gaul on the final package.** T6 to T9, Arverni, Suebi and Nervii, 12 releases, all
reports ok. The reader timeout did not come back.

**Restored after testing.** Removed 25 llm_s1224 saves made by these tests and put
back auto_save.save. All nine baseline hashes match. The packaged app installed the
bridge with its default data folder, vanilla mods and native recruitment for every
faction. Installed Lua matches the source.

## December 24, ROME II look (v0.1.6)

The app still looked like the ATTILA launcher (gold on blue-black, eagle icon).
New look in every window: crimson banner with a Greek key border, umber panels
with bronze edges, Cinzel capitals, Roman numerals for the steps, court letters
on parchment, and a scutum icon drawn for this project (`assets/app_icon.svg`).
No game art is used. Cinzel is bundled under the SIL Open Font License.

- `look.py` holds the colours, font, theme and banner for all Tk windows
  (fallback launcher, F9 panel, uninstaller, companion). `web/styles.css` uses
  the same colours.
- Fixed an older layout fault: at the minimum window size the launch card covered
  the roster buttons. The page now scrolls and the launch row stays in view.
- Example names in messages were ATTILA factions. They are now ROME II ones.
- Checked by rendering the app's own windows to images. A hidden real webview
  reported Cinzel loaded. The packaged app and uninstaller opened and closed
  with exit code 0. test_launcher 60, test_web_launcher 16, test_rome2_runtime 25 OK.
- Not checked: the new look during a live campaign. Bridge code did not change.


## 2026-12-28 — ATTILA Parity Port & v0.2.0 Release Verification

Ported all post-fork ATTILA features into ROME II (preserving all ROME II fixes, native bridge, mod support, fresh campaign launch, and ROME II visual theme):
- **Engine & bridge:** `state_reader` attitude cache (`known_attitudes`), safe `rebels` export, `read.py` Windows lock fix; `state_writer` `cancel_cai_downgrades`, 10 ms `CHARACTER_POLL_GAP_SECONDS` poll throttle, `buildable_cost_by_slot`, `drop_prepared_from_last_result` in `write.py`.
- **AI clients, Player2 & usage limits:** `ai_agent/player2_agent/`, `ai_agent/usage_limits.py`, `model_catalog.py` (`discover_player2`, `newest_medium`), WinGet/Microsoft Store CLI discovery (`agy`, `claude`, `codex`), `--native-ai-fallback` with clear launcher pause notices.
- **Faster End Turns & AI brain:** `PLAN_AHEAD = "early"` (`plan_ahead.py`, `early_turn.py`, `change_filter.py`, `front_checks.py`, `draft_timing.py`), 3-turn `rolling_session.py`, compact prompt format (`prompt_format.py`), dynamic `settle.py` polling, `unfinished_orders.py`, `later_orders`, attack-after-march packet splitting, updated `memory.py` & `combat.py`, and all 5 built-in personality archetypes.
- **Launcher:** Simple mode (`simple_mode.py`, Simple/Advanced switch, rival picker), automatic rivals (`auto_rivals`, `biggest_nearby`, per-campaign `campaign_slots.json` roster), `allow_vanilla` / `lock_native_diplomacy` / `btn-refresh-all` controls, and `build_release.py` v0.2.0 (`ROME_II_LLM_AI_v0.2.0.zip`, 29.13 MB).

### Live test results (isolated `ROME2_AI_DATA_DIR`, disposable saves, SHA-256 baseline verified 8/8 unchanged after restore)

1. **Source live parity test 1 (`Arverni_test.save`, Grand Campaign):**
   - 3 rivals over 3 turns (`rom_aedui` Codex `gpt-6-luna` low / `relentless_warlord`, `rom_sequani` Claude `haiku` low / `grand_diplomat`, `rom_carnutes` Codex `gpt-6-luna` low / `iron_bastion`) with `PLAN_AHEAD="early"`, compact prompts, and `settle.py`:
     - End Turn 1: **17.4s** (10 valid orders, 0 rejected)
     - End Turn 2: **20.2s** (9 valid orders, 0 rejected; `early_turn` caught an impossible `raise_army` at turn start)
     - End Turn 3: **18.2s** (16 valid orders, 0 rejected; captured AI offer forwarded into briefing)
     - Readback after Turn 3 (`turn=4`): all 3 rivals had `mem_history=3`, updated treasuries and forces (`rom_aedui`: 2264g/2 forces, `rom_sequani`: 1662g/2 forces, `rom_carnutes`: 2857g/3 forces).
   - **Player2 live turn (Turn 5, `rom_aedui`):** `player2_session` completed Turn 5 -> Turn 6 cleanly (`valid=7, rejected=0`, 6 units queued + trade deal).
2. **Source live parity test 2A (simulated usage-limit native AI fallback, `Arverni_test.save`):**
   - `rom_aedui` (Codex `gpt-6-luna` low) played Turn 1 cleanly (`valid=3, rejected=0`).
   - `rom_sequani` (Claude `haiku` low) raised a simulated `ModelUnavailableError("claude error: You've hit your 5-hour limit · resets 11:59pm")`. `watch_turns` parsed the reset time (`29 Dec 00:00`), ran fail-safe cleanup (`unlock=rom_sequani, disable_end_turn=false, force_end_turn=True`), handed `rom_sequani` over to ROME II's native AI, and Turn 1 -> Turn 2 completed cleanly.
3. **Packaged `v0.2.0` (`dist\ROME II LLM AI\ROME II LLM AI.exe --worker`, Simple mode + 3 automatic rivals):**
   - **Grand Campaign (`Arverni_test.save`, Claude Haiku low, 3 turns):** auto-rivals `['rom_massilia', 'rom_vivisci', 'rom_aedui']`; End Turns **33.0s**, **39.4s**, **52.9s** (Turn 1 -> Turn 4, clean stop/release).
   - **Caesar in Gaul (`New - Caesar in Gaul (Rome)`, Codex `gpt-6-luna` low, 2 turns):** auto-rivals `['gaul_helvetii', 'gaul_aedui', 'gaul_allobroges']`; End Turns **29.9s**, **25.3s** (Turn 1 -> Turn 3, clean stop/release).
   - **Imperator Augustus (`New - Imperator Augustus (Octavian)`, Claude Haiku low, 2 turns):** auto-rivals `['emp_antony', 'emp_lepidus', 'emp_pompey']`; End Turns **53.2s**, **53.9s** (Turn 1 -> Turn 3, clean stop/release).
   - **Divide et Impera (`New - Grand Campaign (Rome)` + 3 DEI packs, Codex `gpt-6-luna` low, 2 turns):** auto-rivals `['rom_carthage', 'rom_epirus', 'rom_etruscan']`; End Turns **70.9s**, **65.8s** (Turn 1 -> Turn 3, live court-to-court peace refusal `rom_carthage -> rom_epirus`, 18 units queued across turns, clean stop/release).

## 2026-12-28 — OBS Auto-Filming & AI vs AI Match Pipeline (`video/`)

Ported ATTILA's OBS auto-filming toolkit (`video/obs_auto_film.py`, `video/film_match.py`, `video/review_block.py`, `video/VIDEO_PREFERENCES.md`) into ROME II with ROME II-specific scene isolation, UI paths, camera semantics, and guides (`video/AI_VS_AI_MATCH_RUNBOOK.md`, `video/OBS_AUTO_FILMING.md`). All runs used an isolated `ROME2_AI_DATA_DIR`, disposable saves, and verified SHA-256 restore.

### Live filming probes & fixes
- **OBS 33.0.3 Window Capture:** Dedicated scene `"ROME II LLM AI capture"` + input `"ROME II window (LLM AI)"` (`[Rome2.exe]: Total War: ROME 2`, WGC). Leaves ATTILA and user scenes untouched and restores previous scene on exit.
- **Strategic Map & Shroud:** `reveal_shroud` (`revealed=173/173` Grand Campaign, `52/52` Gaul, `187/187` Augustus, `187/187` DEI) colours all regions on first open (`colour_score=0.27–0.42`, `repaints=0`). ROME II uses `layout/radar_things/radar_parent/button_tactical_map` (open), `campaign_tactical_map/tactical_hud/radar_menu/button_tactical_map` (close), `radar_mode_toggles/radar` (Faction Ownership), and `SimulateClick` (added fallback in `state_writer/scripting.lua`).
- **Camera zoom semantics:** Higher `zoom` is closer to ground (`0.85` close-up, `0.60–0.65` regional, `0.55` wide); `scroll_camera` inherits zoom set immediately before it.
- **Failures hit & fixed during bring-up:**
  1. `ui_actions.click("root/...")` failed (`not found: root`) — `ui.lua` expects paths without leading `root/`. Fixed.
  2. `bridge_install.install(game_root, mods=...)` raised `TypeError` — fixed in `film_match.py` to resolve `packs` via `bridge.mods.launcher_packs()` when `mods == "launcher"`.
  3. First `diag_gaul` run had `map_open=False` because fresh Turn 1 intro flyby + `"Objective Issued!"`/advisor popups blocked `button_tactical_map`. Added non-activating `PostMessageW` Escape (`_post_escape()`) + clicking `advice_interface/button_close`, `events/button_tick`, `events/button_accept`. Second `diag_gaul` run passed cleanly (`colour_score=0.286`, 27.8 MB pan).
  4. First `diag_dei` run crashed Lua (`attempt to call method 'settlement' (a nil value)` at `state_writer.lua:4049,4070`) because DEI uses `emp_*` region keys, not `rom_*`. Guarded `region:settlement()` with `pcall` in `state_writer/scripting.lua` and updated `video/matches/dei_diag.json` to `emp_*` keys. Second `diag_dei` run passed cleanly (`colour_score=0.274`, 20.3 MB pan).
  5. `obs_auto_film.py summarize-run` initially reported 0 territory swings on `film_match.py` snapshots (which store `factions` as a list rather than `watched` dict), and `review_block.py` sampled `15s` past EOF on 10s pans. Both fixed and re-verified on `video/rome_vs_carthage_5t`.

### Live `--diag-filter` across all 4 campaigns (all visually inspected)
- **Grand Campaign (`diag_grand`):** `colour_score=0.417`, `24.2 MB` pan.
- **Caesar in Gaul (`diag_gaul`):** `colour_score=0.286`, `27.8 MB` pan.
- **Imperator Augustus (`diag_augustus`):** `colour_score=0.336`, `28.1 MB` pan.
- **Divide et Impera (`diag_dei`):** `colour_score=0.274`, `20.3 MB` pan.

### Full 5-turn filmed match (`video/rome_vs_carthage_5t/`, Claude Haiku low)
- **Setup:** `video/matches/rome_vs_carthage_grand.json` (`rom_rome` vs `rom_carthage`, observer `rom_arverni` neutral, `imperial: "hybrid"`).
- **Part 1 (Turns 1 -> 4, `--block 3 --target-turn 6`):** 0 errors; `rom_rome` captured `rom_italia_etruria` on T2 (confirmed in T3 snapshot & visually in `review/frames_004.jpg`); 4 named pans recorded (`rome_heartland` 18.5 MB, `carthage_empire` 19.1 MB, `sicily_front` 23.0 MB, `mediterranean_sweep` 24.0 MB); paused at `waiting_review`.
- **`repan_seq=1` + clean stop:** Triggered extra pan `pan_turn_004_sicily_repan.mp4` (16.2 MB), then sent `{"stop": true}` -> clean teardown & SHA-256 restore.
- **Part 2 (Resume from `checkpoints/autosave_after_turn_004.save` -> Turn 6):** Played Turns 4–5 with 0 errors (5-turn totals: `rom_rome` 38 valid / 7 rejected, `rom_carthage` 41 valid / 0 rejected, observer `rom_arverni` 1 region / `at_war_with=[]` all 5 turns; all captures `frame_ok=True`, `colour_score=0.402–0.417`); recorded 4 final pans (`pan_turn_006_*.mp4`, 15.5–23.6 MB, all 4 visually inspected via contact sheets); stitched `strategic_map_timelapse.mp4` (1.4 MB); `summarize-run` wrote `MATCH_STORY.md` + `match_stats.json`.

### Match mode verifications (1 turn each, Claude Haiku low)
- **Duel (`video/matches/rome_vs_carthage_duel.json`, `isolate_sides: true`, label `verify_duel_1t`):** Locked war between `rom_rome` and `rom_carthage`, peace & war-lock with everyone else; Turn 1 played cleanly (`rom_rome` 4 valid/0 rej, `rom_carthage` 4 valid/0 rej, both planning directly against each other), map & pan captured, SHA-256 restored.
- **Partners (`video/matches/rome_and_carthage_partners.json`, `ally_lock: true`, `allies_defend: true`, label `verify_partners_1t`):** Locked trade & no-war between `rom_rome` and `rom_carthage`; Turn 1 played cleanly (`rom_rome` 6 valid/0 rej, `rom_carthage` 6 valid/0 rej), map (`colour_score=0.417`), pan (`26.0 MB`), and timelapse (`1.1 MB`) captured, SHA-256 restored.

## 2026-12-29: 30-turn Legend campaign, first attempt (stopped on turn 3)

`video/matches/rome_vs_carthage_legend_30t.json`: Rome against Carthage, both Codex `gpt-6.1-terra` low, Legend prompt, vanilla, neutral observer `rom_arverni`. The run folder is kept as `video/rome_vs_carthage_legend_30t_aborted_t3/`.

- Capture diagnostic passed (`colour_score=0.417`, 24.4 MB pan). Turns 1 and 2 were played without rejected orders. End Turn took 55 s and 66 s.
- `names.lua` gave names to 173/173 regions and 115/115 factions in the turn 1 snapshot.
- **Bug: the models could not order buildings.** `build_options` was empty for all cities of both LLM factions, and early drafts never started. In `collect_faction_prep_data` a commander at sea has `has_region()=false`, but the code only checked that the call did not fail. ROME II's empty region has no `is_null_interface` and fails on `name()`, so the whole preparation stopped and the error was dropped. Rome had two such commanders on turn 2. The code now checks the returned value, and a failed preparation is logged (`prep_error`).
- **Stock AI and buildings:** between turns 1 and 3 one slot changed (`rom_italia_etruria` got `rome_wine_1`). The protection against stock AI downgrades had no native part on ROME II. `rome2.dll` now has `project_info` (kind, ordered building, cancel with refund, engine call `8C8640`). Not yet proven live.
- Closing the game during a run left the cleanup waiting on bridge requests. `film_match.py` now ends as soon as the game is gone. I restored the saves by hand; SHA-256 matched for all 11 files.

## 2026-12-29: 30-turn Legend campaign, second attempt, turns 1 to 10

Restarted from the base save in a new game session. Turns 1 to 10: 200 valid orders, 0 rejected, no model errors, End Turn 54 to 77 s.

- **Confirmed live:** buildings can be ordered again (Rome 2 and Carthage 1 on turn 1), and early drafts were made on all 20 faction turns (Codex held each faction for 1.4 to 18.4 s).
- Only `propose_deal` orders failed after dispatch. They were trade and pact offers refused by the other side; Rome does have trade treaties from earlier offers.
- **Bug: turn 11 footage was covered.** An "Intimidate Opposition" dilemma and the event message list stayed open, so the map frame failed and all four pans were spoiled. The user noticed it. `read_event` did not know `event_dilemma/dilemmaN_window/.../dilemma_button`, and nothing closed `events_dropdown`. `_clear_screen` now handles both before each frame and pan and warns if something still covers the picture. Proven on the open window; the frame (`colour_score=0.416`) and six pans were recorded again.
- `cmd autosave` during the observer's own turn writes `auto_save.save` for that turn. `film_match.py` can resume from a copy named `own_turn_NNN.save` without playing a turn again.

## 2026-12-29: 30-turn Legend campaign, turns 11 to 15

Resumed from `own_turn_011.save` (`film_match.py --resume-checkpoint`): loaded on turn 11 with the same treasuries, memory rewound, no turn played again. 80 valid orders, 0 rejected, no model errors, End Turn 40 to 53 s. No city changed hands between the two sides or by them.

- **Confirmed live:** `total_food` (Rome 14, Carthage 4) and `province` (173/173 regions) are exported and used in the briefing.
- **Bug: refused deals were never remembered.** `_collect_deal_outcomes` looked for ATTILA's `accepted=true/false` in the message. ROME II says "native deal declined ..." or "recipient court declined" and sets `return_value.accepted`. All 47 deals of turns 1 to 15 were lost to `declined_deals`, and Carthage offered Libya the same trade treaty nine times. Fixed; replayed on the saved reports it finds 5 accepted and 42 refused. Live proof pending.
- **Hannibal walked back and forth.** Turn 14 x=122, turn 15 x=146, turn 16 x=122, with orders to (137,288), (134,288), (137,288). The engine takes a different route for targets three tiles apart. The `unfinished_order` note now says that a target a few tiles off can turn a march onto another route. Effect on the models not yet known.
- **Footage:** a selected city leaves `settlement_panel` on screen (Patavium, all turn 16 pans), and the resting cursor shows `Tooltip`. Escape does not deselect. Both are hidden before each frame and pan (`SetVisible`), and all four side lists are closed.
- The stock AI still spends part of Rome's treasury before the model plans (0 to 3,400 gold a turn) on upgrades it is allowed to order, as in ATTILA.

## 2026-12-29: 30-turn Legend campaign, turns 16 to 20

Resumed from `own_turn_016.save`. 66 valid orders, 0 rejected, no model errors, End Turn 45 to 66 s. Rome 7 regions, Carthage 5, unchanged.

- **Confirmed live:** refused deals reach `declined_deals` (first entry on turn 16) and none was offered again on turns 16 to 20. Hannibal kept one route after the new note and entered Iberia on turn 19 (one case, not proof that the note caused it). The automatic choice answered a `dilemma2_window` on turn 18.
- **Weak play, no bug found:** Rome's treasury rose to 14,908 with one building ordered in five turns. It had 24 to 29 build options, mostly swaps of the same level. Army 8 was sent to Cosentia, back to Neapolis and to Cosentia again.

## 2026-12-29: 30-turn Legend campaign, turns 21 to 25

Resumed from `own_turn_021.save`. 74 valid orders, 0 rejected, no model errors, End Turn 34 to 58 s. Rome 7 regions and 15,270 gold on turn 26, Carthage 5 regions and 1,820 gold. Neither side declared a war.

- **Correction:** this entry first said there was no battle. Hannibal's `battles_fought` went from 1 to 2 between the turn 24 and 25 snapshots (and from 0 to 1 between 19 and 20). `combat_updates` was empty both times, so neither the model nor the report was told.

- The turn 21 pans were spoiled once more by `settlement_panel` and the province info box: a selection made during testing stayed active, and the running process still had the older code. Recorded again after a reload. `_hide_selection_panels` now also hides `layout/info_panel_holder`.
- Rome raised one new army (turn 22) and kept its pact with Carthage while "preparing". Hannibal reached the Lusitanian border on turn 22 and turned back because the odds were unfavourable.

## 2026-12-29: 30-turn Legend campaign, turns 26 to 30 and final result

30 of 30 End Turns completed (mean 53.6 s, median 52.4, max 76.7). 487 orders reported valid, 0 rejected, no model errors. Turn 31: Rome 7 regions and 24,853 gold, Carthage 5 regions and 1,774 gold; no war between them, trade agreed on turn 29. Backup restored, all 11 saves match the baseline hashes.

- "0 rejected" is misleading: 11 building orders of Rome and 5 deals with gold were dropped from drafts as `skipped` and never reached the report.
- The stock AI spent 33,220 gold of Rome and 2,836 of Carthage before the model's orders. The new cancel protection never logged a line, so it is **not proven live**.
- City odds ignore an unseen field army inside the city although `gar=` counts it (`_land_garrisons`, `_estimate_combat_power`). ATTILA has the same code.
- **Correction, turns 13 to 16:** targets a few tiles apart do not explain Hannibal's route. On turns 14 and 16 he had the same start and target and went opposite ways. The cause is not known.
- Neither LLM faction fought a siege, so the siege assault fix is not proven live. Unit tests were not run.

## 2026-12-29 12:13-12:27 - Launcher parts carried over from ATTILA (in-game, no LLM)

Changed: Simple mode uses the mods enabled in the ROME II launcher; save/mod warning for Divide et Impera; Stop works
while the game starts; launch backups hold the chosen save, autosave, quick save and scripts (launcher keeps 5; older
backups are not touched); a normal game exit is noted so the next launch can skip the start without mods.

Live, `Arverni_test.save` as a disposable copy:
- 3 launches reached the campaign (80, 80 and 83 s, including the start without mods). Backups held 3 saves plus scripts.
- The start without mods closed with exit code 0 each time. `taskkill /F` gives 1 and leaves `clean_exit` false.
- **Not proven:** leaving a loaded campaign through the menu. The bridge stops answering once the in-game menu opens, and
  the `quit_to_windows` command used by `video/film_match.py` does not quit, so every session here ended with `/F`.
  If that exit does not return 0, the next launch simply does the start without mods as before.
- Stop during the start without mods first took 69 s and left the game open (WM_CLOSE is ignored while loading).
  After the fix: stop asked at 10 s, done at 10.4 s, game closed.
- All 11 saves match the baseline hashes. Tests: test_rome2_runtime 30, test_web_launcher 31, test_launcher 66, all OK
  (run before the Stop fix). Simple mode with real mods was not tried in game.

## 2026-12-29 - ATTILA leftovers corrected and independent review

Offline: desert and snow immunity read from the game's own table (160 factions; Carthage is immune to desert, Rome is
not), no sanitation or ruins for vanilla ROME II, building categories for ROME II names, setup asks again after a
selected mod is updated or removed, uninstall removes our Lua and DLLs, launcher texts, Player2 FAQ.
An independent review found 6 real problems, all fixed. The worst: an offer shown to the human player was recorded as
accepted before the player answered (caused by the earlier gold fix, ROME II only).
Tests: test_rome2_runtime 35, test_web_launcher 31, test_launcher 66, test_faction_ai 173 and the related small modules
pass. The full suite was not run.

In-game (13:16-13:19, disposable copy of Arverni_test, two launches): install, launch (83 s and 85 s, with the recovery
start) and state read work, 115 factions. Attack on an own city answers "target already belongs to this faction",
attack on a city at peace answers "not at war with the owner of rom_thracia_thracia". All user saves unchanged.
Uninstall was tried on a copy of the bridge folder only: logs stay, Lua and DLLs go.
Not tried in game: an LLM turn with the new briefing, an offer to the human player, Simple mode with real mods.

## 2026-12-29 14:39-15:05 - Forced march, dropped routes, turn notes (in-game)

Follow-up to a review of the 5-turn match of 2026-12-28. All on copies of its `autosave_after_turn_004.save`.
That review also found that the old resume let the native AI replay turn 3, so its turns 3-4 mix two timelines.

- **DOUBLE_TIME:** armies the native AI leaves in this stance were shown as `can_move: false`. Live: fleet 10 moved 8 tiles
  straight from it, army 9 after DEFAULT. It is now read as MARCH. Attacking from it was not tried.
- **Dropped route:** army 5 got 16 queued tiles and stopped on the first with 81% movement left, twice in the same way.
  Sending the rest once more made it walk on. The retry step now does that when at least half the movement is left.
  Why the game drops the queue is unknown.
- **Turn notes:** "Not done: 3x recruit_unit (reason)" and "Planned: ..." replace "Validation blocked" and "Unverified
  planner note". The dispatch sentence is gone.
- **3 turns, Helium low (`agy`/`gemini-helium-low`), Rome and Carthage, turns 4-6:** 46 valid orders, 4 rejected, no model
  errors. Carthage put 9 and 10 in DEFAULT on turn 4 and both sailed on turns 5 and 6. Rome took Ariminum on turn 5.
  No route was dropped, so the automatic resend itself was only covered by a unit test and the manual live resend.
- **Building protection seen live for the first time:** turn 6, native AI wanted to dismantle `rom_slum_0` in Picenum,
  cancelled, 500 refunded.
- User saves unchanged after every launch.

## 2026-12-29 - Second round of ATTILA gaps (in-game, disposable copies)

- **Buildings:** 47 buildings compared with the running game. Turns all equal, prices equal except faction and port
  discounts (Carthage +2%, Syria -2%). Prompt grew about 0.5%.
- **Walls:** hidden effects `rom_hidden_walls_8m` / `_15m` decide, not the building name. 11 of 11 battles matched.
- **Encirclement:** without the new `encircle` flag an AI army storms the walls on arrival. With it, Ardiaei 177,
  Liguria 298, Tylis 245, Sparta 126 and Lusitani 214 all held a siege. Liguria then assaulted (decisive defeat).
  Tylis built `gallery_light` and a ladder, then Macedon sallied. Ladders are ready at once, so `can_assault` was always true.
- **Surrender:** Ardiaei (Dalmatia) and Lusitani (Celtica) maintained from turn 4 with the timer at 3, 2, 1. On turn 7 both
  cities were theirs (`GarrisonOccupiedEvent`) without an assault order. Sparta's army at Athens was gone by turn 5, cause unknown.
  An earlier Dalmatia siege ended between turns 8 and 9 without a change of owner, cause unknown.
- **Fleet against a walled port:** Tylis 248 accepted the order, moved once and then stayed at 533,369, with or without
  `encircle`. The flag is therefore sent for armies only.
- **Hannibal's route:** sent from Carthage (277,275) straight to Sicily he does not embark; in the 30-turn match he walked
  west. Sent first to the sea tile (282,277) he sailed and landed at Lilybaeum next turn. Such a move is now refused with
  the boarding tile named. The refusal itself is covered by a unit test, not yet by a model turn.
  Offline check on real matches: the first version would have refused 7 real one-turn army moves (2,384 checked), because the
  path search gives up early. It now also accepts any land route up to about three times the straight distance. 4 are left:
  three at Gibraltar, where this check had no land bridge data, and one of 38 tiles whose land route is over 134 tiles.
- **Fleets, mercenaries, recruit places:** see the gaps table in `rome2/attila_parity.md`. Merging damaged ships not tried.
- **Runner, `agy`/`gemini-helium-low`, Rome and Macedon, 2 turns:** 33 valid orders, 2 rejected, no model errors,
  End Turns 57.6 s and 46.9 s, held 9.04 s on average. `--restore-latest` then replayed the open AI round and played one
  more turn (31.7 s). Rome stormed Velathri on its own.
- **`slot_harness.py`:** all four scenarios pass (saved id, switch A to B and back, different campaign, bridge failure).
  First try failed: `Rome Cesar in Gaul.save` crashes the game even without the mod (see 2026-12-20). It now starts a new
  Caesar in Gaul campaign instead.
- **Flaky test, not fixed:** `test_either_court_can_negotiate_past_planning_limit_before_orders` failed 30 of 60 runs. Two
  letters written in the same clock tick get a random order. Real replies take seconds.
- **Failed first:** the first runner try timed out because unit tests ran at the same time and overwrote `command.json`.
  Another test campaign was lost because its observer had no peace and no regions by turn 10. The runner now stops in that case.
- **Popup:** a victory with captives has no dismiss button. The handler now releases the captives.
- **Independent review of this round:** seven real defects, all fixed.
  - A fleet has no region of its own, so the model was never offered ships and could not order a fleet into port. Earlier
    ship tests had used direct writer commands. Now `enter_settlement` works for fleets. Live through the validator and
    executor: Carthage 10 and Macedon 24 entered port, saw the ships, queued one each and had it next turn (5 to 6, 4 to 5).
  - Armies in one province each got all its free places and mercenaries. They now share them.
  - Recruits queued in an earlier step were left out of the 20-unit limit, and hired mercenaries counted as still queued.
  - A target on a mountain tile could be refused as lying across the sea.
  - The map text could call a walled city unwalled (58 of 118 walled buildings by name).
  - The siege item list in the DLL could write past its buffer with very long keys.
  Only the fleet fix was seen live. The others are covered by tests, except the buffer check.
- User saves: 11 of 11 hashes unchanged after every launch.

## 30 December 2026 — Four Romes, filmed 2-turn trial (`video/four_romes_trial_2t`)

- **Setup:** Imperator Augustus, `video_augustus.save`, observer `emp_armenia`. Octavian `claude-opus-5-6`, Antony `gpt-6.3-astra`, Lepidus `gemini-4-neon-low`, Pompey `claude-sonnet-5-6`, all low. Own character per side, `plan_ahead=early`, `front_agent_mode=faster`. `film_match.py` now takes two or more sides.
- **Live:** 2 of 2 End Turns (99 s, 152 s), 8 LLM turns without a model error, 95 valid and 2 rejected orders. Both map frames and all 11 camera shots recorded. 943 s in total. User files restored.
- **Letters:** 40 in 2 turns (0 in the earlier 30-turn and 5-turn runs with the Legend prompt alone).
- **Treaties:** all 9 offers between the Romes were refused, also after both sides had agreed by letter. Cause: the offer rules demand a refusal at attitude -25 or lower, and the Romes stand near -100.
- **Change:** `config.TREATY_RULES` (`attitude` default, `interest`; match key `treaty_rules`). With `interest`, a court that has exchanged letters with the proposer decides by its own interests.
- **Offline replay with the real models:** the 7 offers of turn 2: 1 accepted with `attitude`, 7 with `interest`. 5 made-up bad offers with `interest`: 0 accepted. Not yet run in the game.
- **Found there, fixed in the next entry:** Lepidus's fleet (cqi 38) stopped at Caralis and never fought, then the engine refused its attack on Pompey's fleet. Antony's `raise_army` failed on both turns ("engine check failed").

## 30 December 2026 — Raising armies and fleet attacks fixed, 3-turn trial without OBS

- **`raise_army`:** failed for Octavian, Antony, Lepidus and Pompey on turn 1. `Candidates` in `rome2.cpp` was 8 bytes too small, so the engine (`97F9C0`, `7F97F0`) overwrote our `model` pointer. Whether it crashed depended on the compiler's stack layout, which is why it worked in earlier builds. `commanders` used the same structure. Now 0x24 bytes. Live: Antony 408, Pompey 409 and Octavian 410 raised and billed.
- **Fleet against a walled port:** the last argument of `98B0A0` (read by `9C0230`) was always 0, so the fleet stopped at the port without fighting, and the engine then refused its attacks on fleets (reproduced with 417). It is now 1 for a fleet without `encircle`. Live: 38 and 417 both attacked Caralis and lost. Probably also the cause for Tylis 248 on 29 December.
- **Trial:** `campaign_data/live_test/runs/four_romes_trial_3t`, same four models, `treaty_rules=interest`, shorter-letter prompts. 3 of 3 End Turns (82, 86, 107 s), 122 valid and 3 rejected orders, no model errors. `raise_army` 2 of 2. Lepidus's fleet attacked Caralis and lost.
- **Letters:** 13 in 3 turns (40 in 2 turns before). **Deals between Romes:** 2 of 6 accepted (0 of 9 before). Two of the four refusals were between courts that had not written to each other, so the old rule applied.
- **Not seen yet:** a battle between two fleets at sea. Pompey's fleet 26 went for Lepidus's embarked army 40 and ended turn 3 about 4 tiles away.
- **After the trial, fleet odds:** Lepidus attacked Caralis because the briefing said 2.67x. It compared the ships' price (mostly the hull) with the land garrison only, and left out 3 garrison ships. ROME II odds now use what the soldiers aboard would cost as land units (`crew_value`, from `main_units`) against garrison, port ships and armies inside, and name walls. Same battle: 0.89x (the game recorded a close defeat). Live check on `video_augustus.save`: crew values reach the state, Caralis 0.89x.
- **After the trial, treaties:** `config.TREATY_RULES` is now `TREATY_INTEREST_FACTIONS`: the match's sides decide by interest with or without letters. Offline replay with the real models and no letters: 3 trade offers accepted, 1 alliance refused.

## 30 December 2026 - four Romes filmed run, first 5-turn block (`video/four_romes_50t`)

- 5 End Turns (95/101/72/61/78 s), no failed planning turns, 11 match pans, 4 extra action pans, 6 clean map frames. The run waits at the turn-6 review gate.
- 25 letters. Octavian took a trade deal and kept talking with Pompey, then declared war on turn 4. Lepidus refused Pompey's 500 gold and declared war on turn 5. Antony took Edessa.
- Octavian's army was ordered to attack Aleria on turns 4 and 5 and ran out of movement both times (31.3 -> 16.0 -> 2.2 tiles away). No battle yet. Lepidus's fleet lost at Agrigentum on turn 5.
- One native order failed in game: Octavian's recruit on turn 2 (`unit unavailable in local recruitment pool`).
- **Fleet odds corrected again:** Lepidus attacked Agrigentum at a shown 1.32x. His fleet fell to 32.5% strength; the land garrison kept 95% and only the 2 port ships were hit hard. `_FLEET_STORM_FACTOR = 0.4` now scales landing crews (Agrigentum 0.53x, Caralis 0.36x; both were real losses). The factor comes from this single measured battle.
- Prepared, not run: `video/matches/four_romes_cleopatra.json` adds Egypt as a fifth AI (Opus; Fable needs usage credits). Resume from `checkpoints/own_turn_006.save`. Untested: what a client state may do in game, such as declaring war.
- **Diplomacy audit after the block (offline checks only, not yet played):**
  - `att` showed our opinion of them, not theirs of us. In 99 recorded offers to native factions it did not predict the answer (AUC 0.49); the target's own number did (0.67, trade only 0.74). ROME II briefings now use the target's.
  - Factions played by a model are marked `court=ai`, and carry no `att`. Courts that have met are always listed. Courts that have not met cannot write to each other, sign deals, or see each other beyond the usual distance rules (`met_courts`). Letter replies to them no longer have to match the attitude tier.
  - `no_contact` marks factions that have not met us. The bridge always refused such deals, but the models were not told. Egypt has met Antony only; Octavian, Lepidus and Pompey have not met Egypt.
  - Filmed matches no longer offer the observer as a letter recipient (`PLAYER_IS_OBSERVER`).

## 30 December 2026 - four Romes and Cleopatra, turns 6 to 10 (`video/four_romes_50t`)

- Resumed from `own_turn_006.save` with Egypt on `agy`/`gemini-helium-low`. 5 End Turns (114/85/116/95/96 s), no failed planning turns, 12 match pans plus action pans, map frames clean.
- Octavian took Aleria, Syracuse and Agrigentum and besieges Caralis. Pompey is down to 2 cities. His fleet sank Lepidus's transports on turn 6. Antony took Iconium, Side and Hatra and lost Tyros and Salamis to Palmyra. Egypt took Augila, which ended the Nasamones.
- Egypt met Lepidus by turn 9 (contact rule confirmed live) and signed a trade deal with them.
- **Problem:** Egypt and Antony wrote no letters in this block. Both had valid recipients and their prompts loaded. The models left `diplomatic_messages` out every turn.

## 30 December 2026 - four Romes and Cleopatra, turns 11 to 15 (`video/four_romes_50t`)

- No failed planning turns, 12 match pans and 2 action pans. Resume point before the block: `checkpoints/own_turn_011.save`.
- Octavian took Panormus, Segestica and Caralis. Pompey has no region left on turn 16 (`SIDE OUT`). Antony took Palmyra and lost Hatra. Egypt declared war on the Garamantes on turn 14 and took Garama, so a client state can declare its own wars.
- Letters: after one changed prompt line Antony (GPT) wrote 13. Egypt (Helium) had the same kind of line in the system prompt and wrote only one reply; its plans leave `diplomatic_messages` empty.
- **Gap: the choice after a won siege is not ours.** Lepidus stormed Siga to annex it. The Mauri became his client state instead and kept the city. The engine has `CCQ_SET_PENDING_BATTLE_OCCUPATION_DECISION` and occupy, loot, sack, raze, liberate and vassal options; the bridge does not use them.
- **Fix for the silent Cleopatra:** the general turn text told every court to leave letters out unless something changed. With `letters_by_character` (match key) the character's own rule decides. Replay of her real turns 12, 14 and 15 on Helium: 4 of 4 answers had a letter, against 0 of 1 before and 1 of 2 with only a reminder. Not yet played live.

## 30 December 2026 - four Romes and Cleopatra, turns 16 to 20 (`video/four_romes_50t`)

- Resumed from `own_turn_016.save`. End Turns 83/92/82/61/67 s, no failed planning turns, 12 match pans and 3 action pans. The dead Pompey court got no turns.
- Octavian took Noreia, Koria and Singidun (28 regions). Antony took Tyros and made peace with Numidia. Lepidus took Rutubis. Egypt ended the Garamantes and signed a non-aggression pact with Lepidus; Numidia's 20-unit army stands near Garama.
- **`letters_by_character` was not enough for Helium.** Egypt wrote one letter in its first draft (turn 16), then left `diplomatic_messages` out on turns 17 to 20 although the rule was in every draft prompt. The replays were single fresh requests, so they did not show this.

## 30 December 2026 - four Romes and Cleopatra, turns 21 to 25 (`video/four_romes_50t`)

- Fixed before this block: courts answering a letter outside their turn were given the reader snapshot, which has no subjects, non-aggression pacts or alliance types. Lepidus therefore denied his client Numidia and did not know his pact with Egypt. `run_turn._with_own_treaties` now adds the last native treaty lists. Confirmed by one replay and live: he names the pact and calls Numidia his tributary.
- Egypt now played by `claude-sonnet-5-6` instead of Helium: 7 letters in the block (2 in the block before).
- Resumed from `own_turn_021.save`. End Turns 82/83/71/59/102 s, no failed planning turns, 3 action pans.
- Octavian 30 regions (took Aquincum and Istros, broke the pact with Dacia), Antony 24 (took Dura, lost Samosata and Thapsacus), Lepidus 14, Egypt 8. Antony paid Egypt twice.
- Known limit, not changed: the native AI builds before a court is held, so some drafted building orders are no longer offered (Antony lost all five on turn 23).

## 31 December 2026 - four Romes and Cleopatra, turns 26 to 30 (`video/four_romes_50t`)

- End Turns 82/67/84/69/92 s, no failed planning turns, 32 letters, 3 action pans.
- Octavian 31 regions (ended Dacia; now at war with the Marcomanni and Quadi, lost Treverorum), Antony 25 (lost Dura, retook Samosata, Thapsacus and Tyros), Lepidus 14, Egypt 9 (beat Akhratan, took Cydamus). Antony and Lepidus signed a non-aggression pact.
- Antony made peace with Media Atropatene on turns 29 and 30. Both receipts show the war ending; Media, an ally of Parthia, was at war with him again by the next own turn. Engine behaviour, nothing changed.

## 31 December 2026 - four Romes and Cleopatra, turns 31 to 35 (`video/four_romes_50t`)

- End Turns 125/93/105/93/64 s, no failed planning turns, 3 action pans.
- Octavian 35 regions (took Kelheim, Octoduris, Vesonto, Budorgis, Bergium; the Marcomanni became his client), Antony 25 (peace with Parthia, now at war with nobody, short of food), Lepidus 14 with 15172 gold, Egypt 9 (lost and retook Cydamus, marching on Capsa).
- Lepidus plans to gather three armies at Leptis Magna, then break his pact and attack Egypt.
- Fixed: Antony planned a war on Armenia, the observer. `config.PEACEFUL_OBSERVER_FACTION` existed but `film_match.py` never set it, so `declare_war` on Armenia validated. It is set now, deals with the observer are refused, and the briefing marks it `court=observer`. Checked on the turn 36 state: war, deal and city attack all refused. Restarted from `own_turn_036.save`; turn 36 letters written before the restart are in `chat_replaced_turn_36`.

## 31 December 2026 - four Romes and Cleopatra, turns 36 to 40 (`video/four_romes_50t`)

- End Turns 82/73/78/87/86 s, no failed planning turns, 32 letters, 3 action pans. No code changes.
- Observer protection confirmed live: Antony dropped his Armenian war because "Armenia is an observer and cannot be attacked".
- Octavian 35 regions (took Tulifurdum, lost Budorgis), Antony 25 (two legions marching on Nahanarvali-held Pulpudeva), Lepidus 14 (still staging three armies against Egypt), Egypt 11 (took Capsa and Cirta).
- Embarked armies cross slowly (about 16 tiles a turn). The readbacks show all movement spent with the land allowance of 2090, so this is the engine, not our orders.

## 31 December 2026 - four Romes and Cleopatra, turns 41 to 45 (`video/four_romes_50t`)

- End Turns 79/59/76/54/82 s, no failed planning turns, 30 letters, 5 action pans. No code changes.
- **Turn 45: Lepidus broke his pacts with Egypt and Antony and declared war on Egypt, as he had planned since about turn 35. Antony, her overlord, was at war with him by turn 46.** Octavian stays out and offered Antony a non-aggression pact.
- Octavian 39 regions (took Treva, Flevium, Virunium, Budorgis), Antony 28 (took Pulpudeva, Antheia, Odessos), Lepidus 14 with four 20-unit armies in Africa, Egypt 13 (took Dimmidi and Iol).

## 31 December 2026 - four Romes and Cleopatra, turns 46 to 50 (`video/four_romes_50t`)

- End Turns 99/100/110/73/68 s. **Antony did not play turn 50: the Codex usage limit ran out.** The run was stopped and round 50 is replayed from `autosave_after_turn_051.save` after the reset; the first version's letters are in `chat_replaced_turn_50`.
- Turn 46: Lepidus stormed Cirta and destroyed Cleopatra's army. The character Cleopatra VII is gone from the turn 47 state and Ptolemy XV leads Egypt. The Egyptian court still writes as Cleopatra (personality file unchanged; left for the user to decide).
- By turn 50: Octavian 40 regions (ended the Semnones), Antony 29 (took Macomades), Lepidus 15 (took Cirta, Cydamus, Capsa), Egypt 10 (took Ibossim).
- Fixed in `film_match.py`: the strategic map showed a tooltip for the region under the resting cursor (10 of 46 pictures). It is hidden right before the picture now. Patched copies of the old pictures are in `strategic_frames_clean`.

### Four Romes film: turn 50 replayed, filming resumed (31 Dec 2026, 01:16)

- After the Codex limit reset, the run resumed from autosave_after_turn_051.save with memory rewound to turn 50. All five courts played the replayed turn 50, Antony included.
- Turn 50: Octavian took Treverorum, Antony took Olbia (Sarmatia), Lepidus took Dimmidi from Egypt. Six letters. Octavian asked Antony for 4,000 gold to attack the Arii; Antony refused.
- Regions at turn 51: Octavian 41, Antony 30, Lepidus 16, Egypt 9.
- The strategic map picture of turn 51 has no cursor tooltip (first live use of the fix), but the map sits 72 px lower than in the turn 50 picture; to be aligned afterwards.
- 12 standard and 5 action shots recorded at turn 51.

### Four Romes film: turns 51-55, a frozen session and a replayed round 55 (31 Dec 2026)

- Five turns played (72-114 s each), all four courts planned every turn. Octavian destroyed the Marcomanni field armies, broke his pact with the Arii (T52), took Setidava and Arsenium, and divided the Nahanarvali lands with Antony by letter (T53). Antony took Pelendava and Petrodava, lost Antheia and retook it. Lepidus took Ibossim. Egypt took Jerusalem.
- At the turn 56 stop the game's scripts stopped answering right after an extra shot with a single waypoint (scroll_camera pts=1 to the spot the camera was already on; the only such pan ever sent). Escape did not wake them. The run was stopped cleanly (5 items restored, hashes unchanged).
- Fix in video/film_match.py, first version: hold the picture and send no scroll. Tested live: the scripts kept answering, but the held picture was framed wrong (open sea, not Macomades). Replaced by a refusal: a pan needs two different places (offline check only; loaded at the next start of the runner).
- Round 55 was replayed from autosave_after_turn_056.save. Territory came out the same. Side effect of such a replay: the native AI spends the first faction's gold before the watcher takes over (Octavian 1246 -> -3385, then 0 at turn 56 instead of 2475; same at the replay of round 50, 245 -> -2755). Not corrected. A checkpoint is now saved at each stop before any extra shot, so a freeze there costs no replay.
- Regions at turn 56: Octavian 43, Antony 32, Lepidus 17, Egypt 9. Two Lepidan legions face Antony's Crassus and Egyptian hosts near Macomades. 12 standard and 6 action shots recorded.

### Four Romes film: turn 56 stopped by the Claude usage limit (31 Dec 2026, about 02:10)

- First version of turn 56: Octavian, Antony and Lepidus played; Egypt's Claude call failed with the 5-hour limit (reset 02:50), so she did nothing on the turn Lepidus attacked her army at Macomades (recorded as a defeat for him). The runner paused at turn 57 by itself.
- After the reset the run was stopped cleanly (5 items restored, hashes unchanged) and turn 56 is played again by all courts from own_turn_056.save. The first version is kept in chat_replaced_turn_56 and replaced_turn_57.

### Four Romes film: turns 56-60 (31 Dec 2026, 02:55-03:05)

- Turn 56 played again by all courts, then turns 57-60; five clean turns (70-106 s). 34 letters (Antony 15, Egypt 12, Octavian 5, Lepidus 2).
- T56: Lepidus beat Antony's Crassus and Egypt's Glyke and took Macomades; Crassus's army was destroyed. T57: Octavian took Pelplin and eliminated the Arii. T58: Antony took Grinev. T59: Octavian took Carrodunum. T60: Lepidus took Augila with both main armies; Egypt's Theodosia took Leptis Magna behind them.
- Cleopatra twice offered Lepidus 1,000 gold for a separate peace while urging Antony on; he refused both.
- Regions at turn 61: Octavian 45, Antony 32, Lepidus 18, Egypt 9.
- Bug: Antony denied on T59 the division of land he had given his word on at T53. Courts were shown only the letters since their own last turn, and his own note kept only his half of the deal. New config.COURT_HISTORY_TURNS (default 0 = unchanged), match key court_history_turns, set to 8 for this film. Offline check on his real letters at T59: 38 letters of T52-59 instead of 10, the promise included, no letters of other courts, about 3,000 tokens more. Loaded by the restart at turn 61.
- 12 standard and 8 action shots recorded at turn 61.

### Four Romes film: turns 61-65 (31 Dec 2026, 03:20-03:33)

- Five clean turns (53-95 s), 34 letters (Antony 15, Egypt 12, Octavian 5, Lepidus 2). First block with court_history_turns 8.
- The longer letter window shows in the letters: Antony writes 'Oblin remains yours to take', Octavian refers to it as confirmed, and Antony did not attack Oblin.
- Lepidus retook Leptis Magna (T62) and stormed Cyrene (T63); Antony's Saturninus left the city before it fell and is at sea near Paraitonion. Two Lepidan armies stand at Garama. Augila went to the Nasamones. Egypt took Yathrib from Himyar (T65).
- Octavian's Barbatus won at Oblin (T65); the Nahanarvali became his client and he is at war with nobody at turn 66.
- Egypt offered Lepidus 2,500 for peace; he asked for 8,000.
- Regions at turn 66: Octavian 45, Antony 31, Lepidus 19, Egypt 9. 12 standard and 8 action shots recorded.

### Four Romes film: turns 66-70, Octavian attacks Antony (31 Dec 2026, 03:45-03:55)

- Five clean turns (70-106 s), 36 letters (Antony 13, Egypt 12, Octavian 6, Lepidus 5).
- T66: Lepidus took Garama; Egypt made peace with him the same turn. Antony made peace with the Nahanarvali, Octavian's new client. T68: Egypt took Augila from the Nasamones and opened trade with Lepidus.
- T69: Octavian broke his treaty with Antony and declared war, after bringing Pacilus, Longinus and Barbatus up to Grinev from T66 under the pact (his own plan; no prompt was changed). T70: he took Grinev. The war also set him against Egypt, Pontus, Cappadocia and Nabatea.
- Regions at turn 71: Octavian 46 (treasury 0, losing money), Antony 30, Lepidus 20 (treasury 22,322), Egypt 9.
- 12 standard and 8 action shots recorded (a ninth, of the Illyrian border, had a wrong region key).

### Four Romes film: turns 71-75 (31 Dec 2026, 04:09-04:17)

- Five clean turns (73-121 s), 26 letters (Antony 12, Egypt 8, Octavian 5, Lepidus 1).
- Octavian beat Censorinus (T73) and took Petrodava (T74); both northern legions of Antony were destroyed. Antony's Ahenobarbus took Piscul (T71) and Zarmizegetusa (T73) behind him. Antony offered peace on present possessions; Octavian asked for both towns back first.
- Antony's three African armies reached the Cyrene region. Lepidus's fleet stands off Gortyna. Egypt took Gerrha (T75) and made peace with Numidia.
- Regions at turn 76: Octavian 45, Antony 31, Lepidus 20, Egypt 10. 12 standard and 8 action shots recorded.

### Four Romes film: turns 76-80 (31 Dec 2026, 04:31-04:39)

- Five clean turns (75-132 s), 29 letters (Antony 11, Egypt 9, Lepidus 5, Octavian 4).
- T77: Lepidus beat Antony's Saturninus near Cyrene; Antony's three armies survived and withdrew to Paraitonion. Egypt and Lepidus signed a non-aggression pact. T78: Octavian retook Piscul. T79: he took Salona. T80: he took Olbia and made peace with Pontus. Lepidus refused Antony's offer of peace without tribute (T80).
- Regions at turn 81: Octavian 48 (treasury 0), Antony 28 (2,277), Lepidus 20 (72,433), Egypt 10 (16,727).
- Checked, not bugs: Lepidus's idle gold (the large-treasury rule applies to him since 15,000; the model does not follow it) and his landing at Gortyna (the army moves about 15-20 tiles a turn at sea and stood 14 tiles away at turn 81).
- 12 standard and 8 action shots recorded.

### Four Romes film: turns 81-85, Codex limit on turn 85, two fixes (31 Dec 2026, 04:45-04:55)

- Turns 81-84 clean, all courts. T81: Egypt took Adummatu. T82: Octavian's Agrippa beat Volusus; Lepidus's landing at Gortyna failed. T83: Octavian took Odessos; Antony's Ahenobarbus beat Longinus. T84: Lepidus destroyed Antony's Scaevola near Cyrene. T85: Lepidus named his price for peace, 20,000.
- Turn 85: Antony's Codex call hit the usage limit (reset 06:11), so he did nothing. The runner paused at turn 86. Stopped cleanly (5 items restored, hashes unchanged); round 85 is to be replayed from autosave_after_turn_086.save.
- Cause of the gold lost at such replays (Octavian 1246 -> -3385 at T55, 245 -> -2755 at T50): the native AI orders dismantlings (500 gold each, 7-8 a turn for Octavian) which the writer cancels with refund on a normal turn. A save written inside the AI round already holds them, and without a turn-start list the cancel step was skipped for the first faction. state_writer/scripting.lua now cancels dismantlings of the loaded round. NOT yet tested live.
- video/film_match.py now also makes own_turn_NNN.save at the start of every observer turn, so a missed turn can be replayed without that side effect. NOT yet tested live.
- Slums (user note, 31 Dec 2026: harmful, to be removed and replaced): Octavian had 8 `rom_slum_0` at turn 85. The native AI ordered their dismantling every turn and the writer cancelled it every turn, while the briefing showed only the building key. Now the writer cancels a slum's dismantling only while the faction's treasury is negative, and `our_faction.slums` lists the slots with a short note (harmful, 500 gold, 1 turn, then build there). Checked offline on the turn 85 state: the note reaches Octavian's prompt with the right 8 slots, Antony (no slums) gets nothing. NOT yet tested live.

### Four Romes film: round 85 replayed, fixes confirmed live (31 Dec 2026, 06:13-06:17)

- Round 85 replayed from autosave_after_turn_086.save with all courts; Antony answered. Octavian took Pelendava again.
- Loaded-round fix confirmed: 7 slum dismantlings cancelled at 500 gold each, Octavian's treasury -3332 -> 168 before his turn. The eighth (Virunium) stood because the treasury was no longer negative; he has 7 slums at turn 86.
- Regions at turn 86: Octavian 50, Antony 26, Lepidus 20, Egypt 11. 12 standard and 8 action shots recorded.

### Four Romes film: turns 86-90 (31 Dec 2026, 06:20-06:46)

- Regions at turn 91: Octavian 52, Antony 24, Lepidus 20, Egypt 11. Octavian took Antheia and Naissos; safe-passage deal for Ahenobarbus kept by both sides; Octavian peace with Cappadocia and Nabatea. 12 standard and 8 action shots at turn 91.
- own_turn_NNN.save written every turn as intended (87-91).
- Slums: clearing without gold for a replacement is a loop. In 27 of 29 cases an empty slot of Octavian became a slum within 1-2 turns, and the native clearings took his last gold (2010 -> 10 on turn 90). The writer now lets a slum clearing stand only while at least 1,500 gold is left; the briefing note adds build costs and the 2-turn relapse. Restarted from own_turn_091.save to load it. NOT yet tested live.

### Four Romes film: turns 91-95 (31 Dec 2026, 06:53-07:06)

- Regions at turn 96: Octavian 53, Antony 23, Lepidus 20, Egypt 12. T91 Octavian took Zarmizegetusa and Egypt broke the Blemmyes pact and took Ptolemais Theron; T92 Octavian refused the peace he had said he would weigh; T95 Egypt declared war on Meroe (Axum joined) and besieges it.
- Resume from own_turn_091.save confirmed: nothing played twice, no gold lost. Slum rule confirmed on turn 91: 4 of 6 clearings cancelled, 1,573 gold left. Octavian stayed below 1,000 gold afterwards, so no slum was replaced yet (10 slums at turn 96).
- Bug at turn 96: the game's 'Duty Calls' window (an Armenian general died, pick a new one) was not handled; it covered the map picture and the 12 pans and blocked the own-turn save. clear_popups now confirms the suggested general (button_hire); pans moved to replaced_turn_96 and recorded again after a restart.

- Turn 96 after the restart: map picture clean, 12 standard and 7 action shots recorded. The general window fix worked live.

### Four Romes film: turns 96-100 (31 Dec 2026, 08:15-08:23)

- Regions at turn 101: Octavian 52, Antony 24, Lepidus 20, Egypt 12. T96 Antony retook Naissos and held Pulpudeva; T98 Traianus destroyed Agrippa's legion; Egypt took Meroe (T98), lost it to Axum and retook Ptolemais Theron (T100); Lepidus sails two legions and a fleet to Gortyna while both of Antony's African legions stand before Cyrene.
- Standard and action shots recorded at turn 101.

### Four Romes film: turns 101-105 (31 Dec 2026, 08:33-08:45)

- Regions at turn 106: Octavian 52, Antony 23, Lepidus 21, Egypt 12. T105 Lepidus took Gortyna by sea with two legions and a fleet; armies face each other at Cyrene and around Naissos/Singidun/Pelendava; Egypt prepares to retake Meroe.
- Standard and action shots recorded at turn 106.

### Four Romes film: turns 106-110 (31 Dec 2026, 08:58-09:08)

- Regions at turn 111: Octavian 51, Antony 24, Lepidus 21, Egypt 14. T106-107 Antony beat Gaius and Longinus and took Singidun; T109 Octavian's peace on present lines accepted (T108 offer refused by Antony's court although his letter accepted it), T110 trade, and Octavian-Egypt peace at Antony's request. Egypt took Aksum (T107) and Meroe (T110). Lepidus sails two legions and a fleet towards Athens; Antony has moved two legions to Greece.
- The run reached its target (111) and closed cleanly; extended to 121 from own_turn_111.save.

- Turn 111: 12 standard and 8 action shots recorded after the restart.

### Four Romes film: turns 111-115 (31 Dec 2026, 09:22-09:32)

- Regions at turn 116: Octavian 51, Antony 24, Lepidus 21, Egypt 14. T111 Octavian-Egypt trade, Egypt broke its pact with Parthia (five eastern enemies joined) and took Petra; T112 Octavian-Antony non-aggression pact, Lepidus's general Seneca beaten at Sparta (army lost); T113-115 Egypt took Hegra, lost Adummatu and Gerrha, lost and retook Petra; T115 Antony paid Egypt 1,500 gold.
- Standard and action shots recorded at turn 116.

### Four Romes film: turns 116-120 (31 Dec 2026, 09:38-09:52)

- Regions at turn 121: Octavian 51, Antony 25, Lepidus 20, Egypt 14. T116 Antony's fleet beat Lepidus's fleet off Crete, T117 retook Gortyna, T120 destroyed Lepidus's own army at sea (one unit left). T118 Antony-Numidia peace, T119 Lepidus made Numidia tributary, Egypt-Numidia peace. Egypt traded cities with Parthia (Hegra, Adummatu, Yathrib, Charmuthas).
- The run reached 121 and closed cleanly. Codex hit its limit while Antony read letters at turn 121 (reset 11:13); his turn 120 had been played.

### Four Romes film finished at turn 121 (31 Dec 2026, 10:00)

- 9 closing shots at turn 121, clean teardown (5 items restored, SHA-256 verified). Final map pictures: `strategic_frames_final/` (121, aligned); `map_timelapse_final.mp4`, `map_timelapse_egypt.mp4`. No unit tests were run.

### After turn 121: refused buildings, idle gold, war text (31 Dec 2026) - offline only, NOT yet tested live

- Refused building orders: the native AI builds before the drafted orders arrive. Turns 85-120: Lepidus 26 refused, 2 accepted; in the slots traced afterwards the native AI had begun a project that turn, often a barracks where he wanted a farm. Now the writer remembers what the native AI began this turn (`cai_projects`), the drafted option is offered again, and `construct_building` cancels the native project with refund and builds the ruler's choice (puts the native one back if that fails). Lua 5.1 syntax check and a small offline check of `offer_cai_slots` passed.
- Idle gold: Lepidus was not at the army limit (imperium 4: 10 armies in `fame_levels`; he had 8 at turn 121, three with one unit). His notes name food (-7 to -13) as the reason not to build. The large-treasury warning now names filling small armies, new armies below `army_cap`, and food buildings first.
- Octavian/Antony/Lepidus prompts: Pompey removed, new text that asks for constant war between the Romes. No war is forced in code. Old versions in `video/matches/four_romes_cleopatra_prompts/until_turn_121/`.

### Final war, turns 121-126 (31 Dec 2026, live)

- New prompts worked: all three Romes at war with each other on turn 121, no model errors. Captures between them: Lepidus Narbo, Tolosa, Burdigala, Massilia, Caralis (from Octavian); Antony Pelendava, Odessos (from Octavian); Octavian Narona (from Antony).
- Building override confirmed live twice: Lepidus's farm replaced rome_military_1 and rome_agriculture_herd_2 of the game's AI at Narbo slot 2.
- Lepidus queued 53 units in turns 121-125 (none of the turns refused a building).
- The 12 fixed pans showed empty places. `_battle_shots` in film_match.py now picks each block's captured cities, sieges and attacks; quiet blocks are filled with border cities. Choice checked offline on turns 101, 116, 126.

- Turn 129 (11:48): ROME II was gone during Octavian's turn, after his last commands had been executed. No crash dump, no Windows error record; cause unknown (looks like a normal close). Resumed from own_turn_129.save.

- Turn 131: Lepidus besieges Rome. Cities Octavian 41, Antony 25, Lepidus 28. Automatic battle shots confirmed live (8 recorded, pictures checked); two showed no action, and the siege of Rome was cut by the limit. Sieges now count more and attacks that have not arrived are dropped (offline check only; needs a restart to load).

### Turns 129-136 (31 Dec 2026, live)

- Lepidus took Roma on turn 131 (also Bibracte, Panormus, Genua, Ariminium, Vesonto, Syracuse, Asculum, Beneventum by turn 135). Cities at 136: Lepidus 36, Octavian 33, Antony 25.
- Claude's 5-hour limit paused the match at turn 132 (12:06 to 12:52); it resumed by itself. Octavian's turn 131 was cut after his main orders.
- New, first live test follows: still clips of captured/besieged cities after every turn (`_record_event_clips`), and `--clip name:region` which loads a checkpoint and only films, no AI.

- Turn 141: cities Lepidus 41, Antony 28, Octavian 25. No model errors in turns 136-140. Event clips confirmed live after every turn (14 clips), reload clips confirmed for Rome before/after (turns 131/132) with no AI call.

- Turn 146: cities Lepidus 46, Antony 30, Octavian 19. No model errors in turns 141-145, 9 event clips and 8 battle shots recorded. Lepidus reports a food deficit of -17 to -29 and is building food; his gold fell from 63,186 to 10,034 and his field armies from 121 to 61 units.

- Turn 151: cities Lepidus 50, Antony 29, Octavian 17. No model errors in turns 146-150. Lepidus's food stays at about -29 and few units are left in his field armies; being checked.

### Food: the native AI built Lepidus into hunger (31 Dec 2026, found at turn 151; fix offline only so far)

- Lepidus's food went from +31 (turn 136) to -51 (turn 143) and -34 (turn 151). In turns 134-144 the native AI spent about 200,000 of his gold on upgrades, among them about 15 `rome_military_main_2 -> 3`, also `rome_city_civil_3/4` and `rome_city_garrison_3/4`. By `building_effects_junction` a `rome_military_main_3` uses 4 food (level 2: 1), `rome_city_civil_4` and `rome_city_garrison_4` 8. The rulers could not see these numbers.
- Fix 1: `bridge/recruitment.py building_food` reads the food of each building from the active packs; build options now show the change, e.g. `/food-3`.
- Fix 2: `cancel_cai_downgrades` cancels (with refund) a building the native AI began this turn if it takes food and the food would be below 0 once everything under construction stands. Same for all LLM rulers.
- Correction: `field forces` in the entries for turns 141 and 146 leaves out armies standing in cities. All armies by briefing: Lepidus 179 units at turn 136, 177 at 146 (worth 118 by strength), 112 at 151 (worth 71).

### Stopped at turn 156 (31 Dec 2026, 14:22): ChatGPT limit until 16:15

- Cities at 156: Lepidus 49, Antony 31, Octavian 14. Units: Antony 209, Octavian 138, Lepidus 72. Lepidus's food is back at +21 by his own food building (before the food fix was loaded).
- Antony had no turn 155 (usage limit), so the match has to be resumed from own_turn_155.save, not 156. The five-turn battle shots of turn 156 are recorded when that turn is played again.
- Not yet tested live: food change in build options, food stop for the native AI.

### Turns 155-161 (31 Dec 2026, live; resumed 16:17 from own_turn_155.save)

- No model errors. Cities at 161: Lepidus 51, Antony 36, Octavian 6 (Budorgis, Pelplin, Olbia, Melgunov, Solokha, Aleria). Units: Antony 250, Lepidus 84, Octavian 48. Lepidus took Calancorum and Salona, Antony Noreia, Petrodava, Grinev, Aquincum, Segestica. Antony's landing at Brundisium was beaten (Traianus).
- Food change in the build options confirmed live. The food stop for the native AI has not been triggered yet (0 cancellations).

- Turn 166: cities Lepidus 52, Antony 38, Octavian 2 (Pelplin, Aleria). Units: Antony 263, Lepidus 102, Octavian 31. No model errors. Three of Antony's legions face Sura at Budorgis; Octavian's Corvus sails from Aleria for Arretium. Lepidus's embarked army 1360 has not got away from Apollonia for four turns; being checked.

- Turn 171: cities Lepidus 47, Antony 40, Octavian 2. Units: Antony 264, Lepidus 108, Octavian 40. No model errors. Antony took Budorgis (Sura lost), Brundisium, Cosentia and Ctesiphon; Lepidus took Noreia and Segestica; Iberia broke with Lepidus and took Virunium, Treva and Calancorum. Lepidus's embarked army 1360 still stands at (402,354) in front of Apollonia, since turn 161.

- Turn 175 (17:36): Claude's 5-hour limit; Octavian had no turn 174, so the match is resumed from own_turn_174.save. Cities at 175: Lepidus 48, Antony 39, Octavian 3. Antony's army in Italy (Gemellus) is lost, Cosentia is back with Lepidus; Antony's food is at -43.
- Turn 176 (replayed from 174, no model errors): cities Lepidus 48, Antony 37, Octavian 3. Units: Antony 226 (148 at full strength), Lepidus 130, Octavian 62. Lepidus retook Brundisium, so Antony holds nothing in Italy.
- Lepidus's embarked army 1360, on a copy of own_turn_174 (observer's turn): move_to to four sea points incl. one adjacent tile, a queued move and a move after replenish_action_points all returned executed, position stayed (402,354); attacks on Apollonia were refused. The control move of another army was not sent (the script skipped it), so the cause is unknown.

- Turn 181: cities Lepidus 50, Antony 33, Octavian 3. Units: Antony 194, Lepidus 156, Octavian 68 (31 at full strength). No model errors. Octavian's general Caepio was beaten at Pelplin by Metellus; Lepidus destroyed Pacilus in Gaul, beat Varro at Singidun, retook Vesonto and Octoduris, and made peace with Iberia. Bergium went Lepidus, then Cherusci. Antony's food is back to +41.

- Turn 186: cities Lepidus 48, Antony 36, Octavian 3 (Aleria, Caralis, Virunium). Units: Antony 243, Lepidus 152, Octavian 59. No model errors. Antony took Istros, Salona, Aquincum, Segestica, Pelplin and Setidava; Lepidus took Treverorum, Dyrrachium and Bergium. Since turn 150 the game had refused 47 of 215 attacks and most of those armies stood still all turn; run_turn.py now sends a refused land army marching towards its target (checked offline on the turn 183 orders). Loaded by the restart here, not yet seen live.

- Turn 187 (18:46): Antony's ChatGPT limit (back 21:19); he had no turn 187, so the match resumes from own_turn_187.save. First live use of the march after a refused attack (Lepidus, turn 187): army 1227 went from (274,490) to (278,494), army 2115 stayed at (288,442) with all its movement.
- Probe on a copy of own_turn_187 (observer's turn): armies 1227 and 2115 had already spent 93% and 100% of their movement there, so their refusals prove nothing. Army 1360 had all its movement and still did not move, also after enable_movement_for_character.
- Turn 191 (resumed 21:21 from own_turn_187, no model errors): cities Lepidus 47, Antony 39, Octavian 5. Units: Antony 261, Lepidus 142, Octavian 88. Octavian took Agrigentum, Panormus and Bavay, lost Virunium and Treva. March after a refused attack, turns 187-190: 6 of 25 attacks refused, 5 of those 6 armies marched (24-100% of their movement in the first readback), army 2115 did not move on turn 187. The run is to end at turn 200 at the latest.

- Turn 196: cities Lepidus 41, Antony 40, Octavian 8. Units: Antony 253, Lepidus 160, Octavian 122. No model errors. Octavian holds all Sicily (Syracuse), took Treverorum, Octoduris and Cirta, lost Bavay, and took and lost Vesonto. Lepidus beat two of Antony's armies at Patavium and lost Limonum and Cenabum to Iberia. Last block: ends at turn 201 (turn 200 played).

- Turn 201 (22:11), end of the filmed run as agreed: cities Lepidus 40, Antony 40, Octavian 5 (Aleria, Caralis, Octoduris, Gergovia, Iol). Units: Antony 273, Lepidus 190, Octavian 143. Lepidus retook Sicily and Cirta; Antony took Dyrrachium and Treverorum. No model errors, no limit. Can be resumed from own_turn_201.save.

## 1 January 2027 - Attacks during an open battle, and gold in `offer_peace`

Copies of `own_turn_189.save` of the Four Romes run.

- **Peace gold: works live.** `offer_peace` with gold now goes out as a `propose_deal` peace. Octavian to the Mauri, 3,000:
  treasuries 6,952 -> 3,952 and 726 -> 3,726, war over. Before, the gold was dropped without a message.
- **Refused attacks: works live.** ROME II refuses every attack while `pending_battle.is_active`. `submit_batches` now waits for
  the end of the battle (`settle.battle_over`) and sends the refused attack once more. Lepidus's three attacks of turn 189, sent
  in his own held turn: army 2245 refused, 0.23-0.25 s wait, then accepted; all three accepted in both runs (originally one).
  Attacks from the test model's own orders were recovered the same way.
- **Test trap:** in the observer's turn the game refused all three attacks with no battle open. Test attacks in the faction's own turn.
- **First run failed after that:** `command.json` stayed locked for over a second (WinError 5, holder unknown) and Lepidus's turn
  ended with an error. The battle check now asks every 0.1 s and `write_command` retries for about 2 s. The next run was clean.
- **Restore can fail:** `film_match.py` waits 2 s after closing the game. Once it was still closing, so the saves were not put back.
  They were restored by hand with `launch_rome2.py --restore`. Not fixed yet.

## 1 January 2027 - Attacks on rebel armies

- **Works live.** Copy of `own_turn_031.save`, Octavian's held turn. `world:faction_list()` has no rebels, so every attack on them ended in
  a nil target. `find_character_by_cqi` now also looks in the faction that owns a `rebels` region, and `attack_character` counts
  rebels as enemies (they are in no war list). Army 528 on rebel army 751: the first attack was accepted and the rebels retreated ten
  tiles; the test model's own second attack destroyed them (decisive victory, 528 kept its 19 units).
- An unknown target now answers "the target army no longer exists" instead of a Lua error.
- Limit: rebels are only found while they hold at least one region. The state reader has the same limit, so others are not shown either.

## 1 January 2027 - Ships in port count in the land odds (offline)

- Checked on the 36 recorded port battles of four_romes_50t, same attacker against the garrison: attacks at 1.25x or more that were still
  lost were 6 without ships, 5 with the crews' value and 3 with the ships' full value. So land odds add the full value of the
  port's own ships (no upkeep) and of docked fleets the ruler can see. Hidden fleets are not used.
- Gortyna, turns 80-82, army 35: 2.51x FAVORABLE before, 0.83x RISKY_REINFORCE now. The real attack was lost with the whole army.
- Small sample, and nearby armies were left out of the comparison. Fleet odds (`_FLEET_STORM_FACTOR`) are unchanged.

## 1 January 2027 - Refused deals name the faction

- `negotiate` returns -2 for every offer the stock AI has answered, accepted or declined, because the game closes the offer itself. The
  first fix trusted answer 2 alone and failed live: no refusal was recognised. The answer code does not tell yes from no.
- **Works live.** Copy of `own_turn_031.save`, Octavian's held turn. An unsettled offer with -2 (or 2) and no change in treaties or gold is a
  refusal: "emp_gaul declined non_aggression_pact". Anything else stays "... not confirmed by the game". A temporary readout of the
  negotiation-close event agreed on all 20 offers: 13 declined (outcome 2) and 7 accepted (outcome 1).
- `_collect_deal_outcomes` marks these refusals as `rejected_by_target`, as before. "recipient court declined" now also names the faction.

## 1 January 2027 - Attitudes of stock factions during turns

- `att` shows what the target thinks of us, but the focused export used in turns left out the attitudes of stock factions. Only 7 of 739
  first prompts of four_romes_50t had any. Saved snapshots are full exports, so offline checks did not show it.
- Stock factions now export their attitude toward the focus factions only. `no_contact` works for them again too.
- **Works live.** Copy of `own_turn_031.save`, Octavian's held turn: 60 attitudes, all equal to the full export, 69 pairs not met. The export
  took 166-309 ms (median about 180), before 157-202 ms. The real prompts of Octavian and Lepidus had the values.
- When a court answers an offer or letter, `build_briefing(answering=...)` and `proposer_diplomatic_standing` use the court's own attitude, as
  ATTILA does. Checked offline on turn 112: Octavian answering Armenia sees -60 (his own), before -9. Not tested with a real human offer.
- Attitudes between AI courts are still not shown.
- `tests/test_state_writer.py`: the focus-export test expects the new values. The Lua tests need `lupa`; without it they are skipped.

## 1 January 2027 - ATTILA's `diplomacy_policy` for free routine offers

- The Python side was already ported but unused: the ROME II prompt dropped the `diplomacy_policy` line and the DLL never asked. Both added.
  `stock_offer` in `rome2.cpp` asks the watcher over the pipe (`policy_only`, 250 ms) for free trade, pact and access offers from stock
  factions. Lua registers those factions by name when the hook starts. Offers between AI courts are left out. No new memory offsets.
- **Works live.** Copy of `own_turn_031.save`, stock factions made offers to Octavian through the bridge during Lepidus's held turn. Octavian's
  own model set `auto_accept: trade, auto_reject: access` (the example from the prompt); both access offers were refused by it. With test
  rules: 6 offers accepted and in force, 5 refused; without rules all 3 were deferred to the model as before. Own attitude -189, -20, -16
  and -9 was left to the model for pacts and access; trade at -20 was accepted. Offers with gold or an alliance never reached the rules.
  Each offer took 0.03-0.08 s.
- Not seen yet: an offer the stock AI started by itself, these are rare (about 14 free ones in 200 turns).
- Repeated refused offers: same code and a similar rate as in six ATTILA runs, so left as it is.

## 1 January 2027 - Ships cannot end a move in the Ionian Sea (cause unknown, worked around)

- `main_emperor` pathfinding tiles carry a zone id in bytes 6-7. Zone `6310` (5,775 tiles, x 314-437, y 235-315) took no order in
  four_romes_50t: 89 of 89 blocked (51 fleets, 38 embarked armies). All other sea zones together: 71 blocked of 539. Ground type does
  not matter, ocean tiles of other zones work.
- **Live**, copy of `own_turn_161.save`, Antony's held turn, movement refilled before each order. Targets outside the zone: arrived, also
  two tiles from its edge. Targets 1, 5 and 20 tiles inside: `move_to` answers ok, no movement, also queued, with a second fleet,
  from the other side and after `reveal_shroud`. In the match, an order from (290,285) to (345,235), beyond the zone, was carried out and the
  fleet stopped inside at (318,260) when its movement ran out. Stock AI fleets also stopped inside it.
- Water of path class 2 is closed: no ship stood there in 200 turns (0 of 1,307 positions).
- **Live, other seas**, copy of `own_turn_186.save`, each region's own fleet in its held turn, three targets per zone: zones 4b10, 7511, 1a10,
  0410, 2311, 9511, 7111, 0510, 0411 and ff10 arrived 3 of 3. 9a10, 9f11 and 2211 were under way or entered. 6310 stayed 3 of 3. Small zone 8611
  stayed 1 of 1 but took 4 of 4 orders in the match. Untested: the Caspian (b210, no ship in 200 turns) and the small zones 1910 and 2d11.
- **Fix**: `ROME2_NO_STOP_ZONES` in `terrain_map.py`. `validate_orders` sends such a move to the nearest stop by water and adds a `note`, shown in
  `movement_outcomes` and in the next turn's history. If the ship is already there, the order is refused with the same fact.
  Replay of the 89 blocked orders: 89 redirected.
- **Live, fix**, normal turn loop with the model's reply replaced by fixed orders. `own_turn_161.save`: fleets 1575 and 1639 moved to (436,268) and
  (411,249); next turn a target beside the stop was refused with the reason. `own_turn_126.save`: fleet 22 and embarked army 1239 moved. Embarked
  army 1313 was blocked at (421,285) in the first round and moved in the second. Alone, and with the fleet 2 tiles away, the same tile took it
  (`fix_test_sea7`), so three orders at the same moment are the likely cause. The turn 127 prompt showed the notes.
- A crash during testing (`fix_test_seas2`, 17:15): refill and move orders sent 0.2 s after a ship seemed to have stopped. Last order: 1575 to
  (436,255). Cause not proven. Later runs with longer pauses had no crash. An order to a sea very far away was refused without movement.

## 1 January 2027 - Strategist income and disband_army

- In four_romes_50t 13 of 244 strategic reviews had `net_income`. The finance probe runs at turn start and the live refresh after orders built a
  briefing without it. `restore_briefing_context` now keeps `income`, `expenses` and `net_income` (totals of the last finished round).
- One sentence in the strategist prompt says which orders exist. `disband_army` is back in the order examples with one neutral sentence and no reminder.
  Two prompt checks in `tests/test_faction_ai.py` that required it to be hidden now expect it.
- **Live**, copies of `own_turn_161.save`, cheap model. Fixed orders (`fix_test_25`): Lepidus disbanded fleet 30 and army 1819, 1 unit each. On turn 162
  both forces and both generals were gone, and the history said "disbanded army" with no lost-army entry. Real model turn (`fix_test_25b`):
  after two live refreshes the review had income 24,240, expenses 15,122 and net 9,118, and its economy advice used +9,118.
- Both reviews seen had no tax or edict advice, which is too few to call it gone. The model did not choose `disband_army` by itself in the two turns it played.


## 2027-01-01 - The stock AI no longer combines a ruler's weak units (in-game)
- Four Romes match: the stock AI combined weak units of the rulers' armies 53 times without an order, for example
  Antony's 20 units at 32% into 9 at 83% on turn 36. The history then called it "battered".
- First attempt failed live (`video/fix_test_27`): redirecting the merge command (82D5DF) changed nothing, the counter
  stayed 0 and five armies were combined down to 9-11 units. The stock AI does not use that command.
- The stock AI plans a merge at BC55D0 if a unit needs more than one turn to replenish (86DE00, called only at BC5653).
  That call is now redirected together with the diplomacy hook: units of a watched court report no wait.
- Live on the same save (`video/fix_test_27b`, turns 36-39, no model calls): all six armies kept 20 units and went
  from 32-50% to 81-99% in two turns. `merges_refused` in `debug_hooks` rose to 401 (it counts unit checks).
  The Iastae, played by the stock AI alone, still combined 19 units into 17. Backup restored and verified.
- `merge_units` is no longer shown to the rulers. The validator still accepts it.
- Offline replay of the 200 turns: 22 hunger notes, 13 "now leads" notes, no "battered" note without a real loss.

## 2027-01-01 - Real reasons for refused recruits (in-game), slow front agents (offline)
- "unit unavailable in local recruitment pool" (42 of about 2,630 recruit orders in the Four Romes match) hid several
  reasons. `recruit_unit` now names them. Seen live (`video/fix_test_29`, `29b`, `29c`, no model calls): army already has
  20 units; not available where the army is now; not enough gold with price and rest; none left for hire here.
- Engine code 32768 came both times when units plus units in training reached 20 (17+3, 16+4). It now reads "army has 20
  units with those in training". That wording and "recruitment queue is full" were not seen live.
- Code 1 came all four times for a mercenary whose stock had just been used up.
- Mercenaries join with and without muster, and a newly raised army can hire them on the same turn. So the 8 refusals of
  one-unit armies (turns 10 and 102) stay unexplained.
- `ask_front_agents`: a front agent that fails now changes nothing and the other answers count. Only if all fail does the
  drafting session check everything. Shown offline with stand-in agents, not seen in a live turn. Backups restored.

## 2027-01-01 - Refused siege equipment (match logs, offline)
- All 15 refusals came from `maintain_siege`: its prompt example had `"equipment":"auto"`, which also sent a build order.
  The stock AI had filled the queue by then: more items than ordered in all 8 sieges with a later view.
- Now `maintain_siege` only maintains and `build_siege_equipment` only builds (the siege is kept with it). A new siege
  still orders its first item. Checked offline on the sent actions, not in a live siege.

## 2027-01-01 - Upkeep of every recruit, food of quiet-city upgrades (in-game)
- 40% of recruit options in the Four Romes match had no upkeep: `db_units` holds only units that some army on the map
  already has. The recruit probe now sends upkeep and turns itself.
- `top_interior_upgrades` now has `food_change`, as `build_options` already did.
- Live prompts on turn 161 (`video/fix_test_24`, no model calls): 104 recruit options, none without upkeep
  (`Rom_Onager:406g/1t/upk120`). 15 of 16 quiet upgrades show a food change; the other changes none or is not known.
  Backup restored.

## 2027-01-01 - Armies "blocked" beside enemy cities; orders paired with the wrong answers
- `MAX_CITY_STAGING_TILES` 11 -> 14. The ATTILA value left armies at 11-14 tiles "blocked" instead of `staged`, although the
  game lets them no closer. Match replay (offline): 32 of 47 marches blocked within 14 tiles of the city become `staged`.
- **Live**, scripted orders, no model calls. `own_turn_166`, army 2083 at 12.2 tiles from Ctesiphon: 3 of 3 steps closer refused,
  sideways and away carried out. Army 1315 attacked, 2083 lost strength too (2000 -> 1852), city taken (`video/fix_test_11_166`).
  The Budorgis armies in that run do not count: probably in camp stance.
- **Live**, normal turn code (`video/fix_test_11b`): 2083 reported `staged`, attack by 1315 with `support_cqis` [2083] accepted.
  This time it became a siege, not a battle; the reason for the difference is unknown.
- Cyrene, `own_turn_116`: steps to 19.4 tiles carried out, to 17.3 and 15.3 refused. Not covered by the new limit.
- Army 1360 at Apollonia, `own_turn_181`: moves refused, attack carried out (and lost).
- Wrong "moved" reports (turns 197, 198): first recruits of a raised army came back as an answer without a batch, so later
  answers shifted by one. `submit_batches` now adds that batch, and an empty answer for a skipped siege batch. Checked with
  stand-in answers only, not in the game.
- Is it the sea? (offline, movement map) 32 marches blocked over 14 tiles from their city could be matched to an order: all start and
  end on land, 27 have no sea on the straight line, and crossing into another map zone is not blocked more often. Cyrene is solid land
  and has no fixed limit: in the match (434,214), 13.4 tiles away, was reached on turn 84, while (435,216) and (435,218) were refused.
  Cause unknown. 1360 was embarked, 3.6 tiles from Apollonia and 5.4 from an enemy fleet in port; probably held there, not proven.

## 2027-01-01 - Slums: empty slots shown, demolitions no longer ordered twice
- Four Romes match: 220 slums cleared in LLM cities, 167 came back, most within two turns (Octavian 130 of 144). 62 of 71 slum demolitions
  ordered by rulers were refused as "busy"; 60 of those slums were gone a turn later, so the game's AI was clearing them.
- The `slums` block is replaced by `empty_slots`: up to two fitting buildings per city with an empty slot, and what a slum costs.
  Upgrades no longer push an empty slot out of a city's options. `dismantle_building` on a building already being demolished
  answers ok, "already being demolished".
- **Live**, `own_turn_106`, Octavian, no model calls: 13 cities listed in about 1,400 characters (`video/fix_test_21`). The same demolition
  sent twice more: ok both times (`video/fix_test_21b`). There the first demolition was ours, not the AI's.
- Not seen live: a building started from the new list. The one order sent failed, by the numbers for lack of gold (about 977, less 500
  for the demolition, price 776). Order checks do not count the 500 gold.

## 2027-01-01 - Letter history in normal games
- `COURT_HISTORY_TURNS` 0 -> 8, the value the Four Romes matches used. Not tested in a normal game yet.
- Treaty answers by interest (`TREATY_INTEREST_FACTIONS`) stay limited to filmed matches until the diplomacy rework.

## 2027-01-01 - Independent code review before the push
- Fixed, checked offline: a resent attack kept the index of its small batch and counted as never sent; replacing a project of the game's AI
  was refused although its gold comes back; a small new army could pass for a destroyed one; a just refused empty slot stayed in
  `empty_slots`. Armies staged 11-14 tiles from a city may try to get closer again: in the match the same army did at 5 of 10 cities.
- Fixed, not tested: film_match waits for the game to close before it restores the saves; `--clip` needs `--label`; a refused recruit of a
  besieging army names the siege.
- **Live** after these fixes (`video/fix_test_review`, turn 166): staging, supported attack and restore work as before.
- A court that answers another AI court's offer or letter sees its own attitude to it again, as in ATTILA: the treaty rules refer to it.
  In its own turn attitudes of other AI courts stay hidden. Checked offline on turn 100.
