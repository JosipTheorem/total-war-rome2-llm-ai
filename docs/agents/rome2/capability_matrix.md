# ROME II capability matrix

Status: **pass** = executed in game and verified by readback; **fail** = executed, no effect;
**untested**; **stub** = ROME II native stand-in returns "not supported" (needs implementation).

## A. LLM-controlled AI factions through the ATTILA protocol (the real product path)

Run with ATTILA's `python -m ai_agent.faction_ai.watch_turns ...` against ROME II (see `architecture.md`).
Save: disposable `llm_test_Arverni_test.save` (`main_rome`, human `rom_arverni`, LLM `rom_aedui`).

| ATTILA action / feature | ROME II status | Evidence / note |
|---|---|---|
| `state_reader` snapshot (`read.py`) | pass | 782 KB state.json, 77 ms |
| Turn hold and release | pass | Luna low completed 5/5, 10/10 and 15/15 in separate five-turn blocks with normal process checks |
| Claude | pass (1 turn) | 6 valid orders, later quota limit |
| Held AI movement | pass | T12 reader confirmed exact moves for Carnutes 269 and Sequani 319 |
| Attack settlement | partial | Three ACKs without capture or siege at Nemetocenna. New distance guard tested offline |
| Held army garrison entry and exit | pass for tested paths | luna8 T7 join 589 inside by T8. 319 and 251 moved out using move_to. Standalone leave_garrison on observer turn inconclusive |
| Stances | unresolved | Writer receipts alone are inconclusive |
| War, peace and trade | pass for tested paths | Helvetii war and consented peace with Arverni, reciprocal Aedui trade with Treverii |
| Player peace offer | emulated | Queue tested for decline, acceptance and replay rejection |
| AI proposals | partial | Gaul gift 200 and paid trade 500 verified. Luna recipient declined 200 and accepted 1000 in Augustus, both read back. Other AI decisions use an attitude rule |
| Incoming native AI offers and diplomacy lock | stub | No engine interception. Court routing only covers bridge proposals |
| Settlement recruitment | partial | Real DB price debits verified. Iceni 9/9 delivered and billed after switching to faction transitions. Field recruitment unverified |
| Raise army | partial | Carnutes 572 with explicit levy and Slingers cost 490. General automatic |
| Siege detection | partial | Negative readback verified. Positive case and siege orders outstanding |
| Slot inspection and repair | partial | Nemossos probe read barb_artisan_1. Health setter unverified, writer rejected repair |
| Construction, merge, transfer, disband and general selection | stub | Native construction left to game AI |
| Popup handling | partial | Test watcher declined and dismissed a negotiation reply. Observer dismissed info events |
| Fresh campaign start | partial | Gaul Arverni 5/5, packaged Augustus Antony 5/5. Fresh Grand Campaign menu entry untested |
| Launcher and F9 | partial | Windows worker installed, launched, attached, watched and cleaned up. F9 tested programmatically only |

## B. ROME II command layer and UI checks (human faction, earlier work)


Status: **pass** = executed in game and verified by state readback; **fail** = executed, readback shows
no effect; **untested**; **n/a in Lua** = no Lua API found (candidate for UI-driven or native, Phase 5).
Save: disposable `llm_test_Arverni_test.save` (`main_rome`, `rom_arverni`). Raw records:
`research/rome2/dumps/live_checks.jsonl` (gitignored). Reproduce with `python bridge/live_check.py <check>`.

| Area | Capability | Command / API | Status | Evidence (2026-12-20) |
|---|---|---|---|---|
| Read | Full campaign snapshot | `client.py state` | pass | 115 factions, 173 regions, 60 ms in game |
| Read | API discovery | `client.py api` | pass | `research/rome2/dumps/api.json` |
| Read | Settlement addresses | generated from `campaign_map_settlements` | pass | 684 stock records indexed offline. 172/173 regions keyed in earlier live check |
| Turn | End turn and wait for next player turn | `cmd end_turn` -> `end_turn(true)` | pass | turn 1 -> 2, `is_player_turn` true |
| Turn | Turn events | `client.py events` | pass | FactionTurnStart/End recorded |
| Move | Move army | `cmd move cqi,x,y` -> `move_to` | pass | cqi 71 (198,450) -> (196,448) exactly |
| Move | Leave settlement by moving | `cmd move` | pass | cqi 69 left Gergovia to (190,447) |
| Move | Move onto settlement tile | `cmd move` to settlement x,y | fail | stops adjacent; use `join_garrison` |
| Move | Enter settlement | `cmd join_garrison cqi,region` | pass | needs `settlement:<region>:<settlement_key>`; `settlement:<region>` silently no-ops |
| Move | `leave_garrison(char,x,y)` | `cmd leave_garrison` | fail | no effect; use `move` instead |
| Army | Stance ambush / default | `cmd stance` -> `force_character_force_into_stance` | pass | `is_ambushing` true -> false |
| Army | Other stances (march, raid, muster, set_camp, patrol...) | `cmd stance` | untested | enum names from DLL |
| Army | Attack army | `cmd attack cqi,target_cqi` | untested | needs an enemy in reach |
| Army | Attack / besiege settlement | `cmd attack_settlement cqi,region` | untested | |
| Army | Unit exchange / merge | `cmd seek_exchange` | untested | opens the exchange; transfer itself is UI |
| Economy | Tax rate | `cmd set_tax_rate band=0..4` | pass | band n -> tax_level 70/90/110/130/150, tax_category n |
| Diplomacy | Declare war | `cmd declare_war target` -> `force_declare_war` | pass | volcae treaty -> `at_war` |
| Diplomacy | Forced peace | `cmd make_peace` -> `force_make_peace` | pass | volcae `at_war` removed |
| Diplomacy | Forced trade agreement | `cmd make_trade_agreement` | pass | carnutes -> `trade_agreement` |
| Diplomacy | Offers to AI that it can refuse | - | n/a in Lua | `force_diplomacy` only toggles options |
| Recruit | Recruit land units into an army | `python bridge/ui_actions.py recruit <cqi> <unit_key>` (UI: forces list -> recruitment panel -> card) | pass | Slingers 5390->5110 (280), Youths 4900->4580 (320 = card cost), units 9/20 -> 12/20 |
| Recruit | List recruitable units with cost/turns | `ui_actions.py recruit_options <cqi>` | pass | 4 Celtic options with costs read from the cards |
| Recruit | Mercenaries | `button_mercenaries` | untested | |
| Build | Construct / upgrade building | UI popup `popup_upgrades` | fail | popup is mouse-hover driven: SimulateClick on slot, ForceEvent, SetVisible(true) all leave it hidden and option clicks do nothing (treasury unchanged). Phase 5 candidate |
| Build | Demolish | `instantly_dismantle_building` | untested | instant (cheat-like) |
| Tech | Start research | `ui_actions.py research <tech_key> [category]` (UI: button_technology -> card) | pass | `research_queue_idle` true -> false, card state `researching` |
| Agents | Recruit / actions | - | n/a in Lua | `create_agent` exists (free spawn, cheat) |
| Politics | Senate / party actions, marriage, adoption | - | untested | `faction:politics()` not yet explored |

Known landmines: `character:is_carrying_troops()` crashes natively (denied in the reader); after any crash
the next modded start shows `mod_question_dlg` until one clean no-mod start (handled by `launch_rome2.py`).
`action_points_remaining_percent` stayed 0 after a move and read 100 later in the same turn: not reliable
as a "has movement left" signal yet.
