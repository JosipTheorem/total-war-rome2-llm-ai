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
| Attack settlement | pass for tested paths | Native garrison order in Gaul T3. Suebi owned Vesontio by T4. Distant targets can require multiple approaches |
| Attack army | pass for tested path | T7 CharacterCompletedBattle names Siraces 320 attacking Cimmeria 192. T6 Parthava only approached before enemy counterattack. December 24: Boii 86 destroyed Suebi 109 |
| Held army garrison entry and exit | pass for tested paths | luna8 T7 join 589 inside by T8. 319 and 251 moved out using move_to. Standalone leave_garrison on observer turn inconclusive |
| Stances | partial | December 24: synchronous engine call with refusal reason. Muster, march and default pass. Camp, ambush, raid and march also pass in the field (Aedui 251), camp and ambush are refused in settlements. Earlier: Native muster verified on three Augustus armies T2 and six new units T3. Suebi 128 march/default confirmed T7. Camp, raid and ambush stayed default at movement_percent 100 |
| War, peace and trade | pass for tested paths | Helvetii war and consented peace with Arverni, reciprocal Aedui trade with Treverii |
| Offers to the player | pass | The game's own window: pact, trade, alliance, access, payment, peace, accepted and declined. App queue as fallback, its buttons tested in the real window |
| Offers from the player | pass | Real Haiku courts accept and refuse in about 2.5 seconds. Exact treasury check |
| AI proposals | pass for tested terms | Native peace, trade, payments, non-aggression pact, defensive and military alliances, mutual military access. Single treaties, or trade, access and one pact or alliance in one deal, optional payment. Trade, access and pact with 300 verified |
| Treaty cancellation | pass | Pact, defensive, military and generic alias, refusals, same-bundle war. Direct engine call, both sides read back, stable two turns later |
| Incoming native offers | pass for AI rivals | Deferred Pictones peace and Namnetes pact. Carnutes offered the pact back, paid 100 and verified treaty. Unwatched AI evaluated normally. Stock offers from watched rivals are declined |
| Recruitment | pass for tested paths | 9/9 settlement fallback deliveries billed. Native provincial recruitment delivered Warriors in Gaul. Augustus net +27 cards by T6. Delayed billing tested in Lua 5.1. Real interrupted-save settlement billing still unverified |
| Raise army | pass | December 24: engine creator with real cap and price. DEI army 731 for 600 plus two queued units, second raise refused at 2/2. Earlier scripted path: Explicit roster 490. Existing commander 2 with Leves 675, generated commander 576 with Levy Freemen 535. A failed replacement can leave the initial general in place |
| Siege control | pass for tested paths | Liguria 298 siege, equipment queue 1 to 2, maintain state 12, assault state 1 with matching encounter. December 24: Massagetae 131 took over a stock AI siege, maintained it, then captured Korasmia a turn later |
| Construction and repairs | pass for tested paths | Aedui salt repair 680 and farm 700, completion and health 100. Luna upgrades on held turns |
| Demolition | pass for tested path | Packaged worker, Samnium slot 2 queued at zero cost then empty T2. Olive and port intact |
| Land unit management | pass for tested paths | Hastati 40+25 to 65, two levy transfers and one disband verified by rosters |
| General appointments | pass for tested paths | Antony existing 16 and generated 410 preserved unit counts and cost 575 each |
| Popup handling | partial | Test watcher declined and dismissed a negotiation reply. Observer dismissed info events |
| Fresh campaign start | partial | Fresh Rome 10/10, Gaul 12/12 and Augustus 12/12. Two rival courts each |
| Launcher and F9 | pass | Packaged app installed, launched, attached, watched and cleaned up. Overlay above the live game with focus return, chat answered by two courts. F9 itself was not pressed |

| Long match, 200 turns | pass | `video/four_romes_50t`, 30-31 December. Three LLM courts on all 200 turns, resumed many times from saves. One unexplained game exit (T129) |
| Fleet storms a walled port | pass | Caralis, 30 December. Both fleets fought and lost. Odds use crew value; the 0.4 storm factor comes from one battle |
| Replace a stock AI building | pass | Narbo slot 2, T121-125. Native project cancelled with refund, the court's farm built |
| Food change in build options | pass | Shown to the courts live. The food stop for the stock AI has never triggered |
| March after a refused attack | partial | T188-200: 8 of 11 armies moved. Land armies only |
| Choice after a won siege | missing | Occupy, loot, sack, raze, liberate or subject is decided by the game |

### ATTILA campaign comparison, December 23 follow-up

| Feature | Evidence and remaining work |
|---|---|
| Fresh Rome | T6 observer, ten Luna Low releases for two rivals, zero pending |
| Packages | Trade + pact + optional payment passed direct bilateral refusal, acceptance and replay checks. Trade, access and either alliance in one deal pass. Client states and satrapies pass. Haiku courts refused twice and, with a prompt leaning that way, accepted once |
| Break before war | Pass December 24 for all four force_break calls. War is refused if the cancellation fails |
| Court response | Deferred notification differs from ATTILA's immediate request. Stock AI offers sent for a watched rival are declined in the response hook (2 live under DEI). Since 0.1.5 the stock AI of a watched rival cannot declare war or make offers (9 wars logged, none by a watched rival). Player proposals are answered by the court at once |
| Terrain and economics | Static PPD land and sea grids in all three campaigns. Egypt taxes 3530 independently matched. Recurring income and expenses come from the engine summary (Carnutes 2398, exact). Ground types and land bridges come from memory (main_rome and main_emperor nine crossings, main_gaul one) |
| Checkpoint | Aksum-only experiment excluded. Verify ordinary campaign save/reload separately |
| Loading an autosave | pass | The round waits for the courts. Antony, Lepidus and Egypt all held on the Augustus autosave |
| Movies | pass | 19 seconds of a stock movie inside a held turn, session continued |
| Recruitment and raising | Per-unit billing and same-site retry guard added. Live interruption and failed replacement need verification |
| Augustus attacks | Egypt 62 took Ammonium and Augila. Antony 20 approached Galatia 415, no engagement verified |
| DEI | pass | Haiku rivals T1 to T20 over several sessions: recruitment, 16 buildings, an assault on Tyros (lost), diplomacy, stances, native raise and cap. DEI charges recruits to the region population by itself (525 men for 3 units) |
| v0.2.0 parity & package | pass | Full ATTILA parity (Simple mode, auto rivals, `PLAN_AHEAD="early"`, compact prompts, `settle.py`, usage-limit fallback, Player2, 5 archetypes). Packaged v0.2.0 verified live with 3 automatic rivals each: Grand Campaign (3 turns, Haiku low), Gaul (2 turns, Luna low), Augustus (2 turns, Haiku low), DEI (2 turns, Luna low). Player2 & simulated usage-limit fallback verified live. See `attila_parity.md` and `experiment-log.md` (2026-12-28) |
| OBS auto-filming (`video/`) | pass | Dedicated OBS scene (`"ROME II LLM AI capture"`), `reveal_shroud` + Strategic Map Faction Ownership capture (`colour_score=0.27–0.42`), `set_camera` / `scroll_camera` named pans, `--diag-filter` passed across Grand Campaign, Gaul, Augustus & DEI; full 5-turn filmed match (`rome_vs_carthage_5t`) with timelapse, `repan_seq`, checkpoint resume & `summarize-run`, plus Duel (`isolate_sides`) & Partners (`ally_lock`) verified live |
| v0.1.5 package | pass | Augustus, DEI and Rome with three rivals each. Runs and numbers in the experiment log |
| v0.1.4 package | Pass. Three rivals each: Gaul 18 releases, Augustus 12 and 10 after a reload, DEI 15, all ok with nothing pending. Two Augustus tries and one DEI try stopped on player windows the test observer could not handle |
| v0.1.3 package | Pass. Two rivals held and released over two turns, save and reload equal in ownership, rosters, treasuries and court ID |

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
| Army | Attack / besiege settlement | native order 98B0A0, `encircle` flag | pass | 2026-12-29: Ardiaei 177 held a siege over turns, Liguria 298 encircled and then assaulted |
| Army | Unit exchange / merge | `cmd seek_exchange` | untested | opens the exchange; transfer itself is UI |
| Economy | Tax rate | `cmd set_tax_rate band=0..4` | pass | band n -> tax_level 70/90/110/130/150, tax_category n |
| Diplomacy | Declare war | `cmd declare_war target` -> `force_declare_war` | pass | volcae treaty -> `at_war` |
| Diplomacy | Forced peace | `cmd make_peace` -> `force_make_peace` | pass | volcae `at_war` removed |
| Diplomacy | Forced trade agreement | `cmd make_trade_agreement` | pass | carnutes -> `trade_agreement` |
| Diplomacy | Offers to AI that it can refuse | - | n/a in Lua | `force_diplomacy` only toggles options |
| Recruit | Recruit land units into an army | `python bridge/ui_actions.py recruit <cqi> <unit_key>` (UI: forces list -> recruitment panel -> card) | pass | Slingers 5390->5110 (280), Youths 4900->4580 (320 = card cost), units 9/20 -> 12/20 |
| Recruit | List recruitable units with cost/turns | `ui_actions.py recruit_options <cqi>` | pass | 4 Celtic options with costs read from the cards |
| Recruit | Mercenaries | native `mercenaries` | pass | 2026-12-29: Rome 5 hired Mer_Ita_Spear, 148 paid once, 10 to 11 units |
| Build | Construct / upgrade building | UI popup `popup_upgrades` | fail | popup is mouse-hover driven: SimulateClick on slot, ForceEvent, SetVisible(true) all leave it hidden and option clicks do nothing (treasury unchanged). Phase 5 candidate |
| Build | Demolish | `instantly_dismantle_building` | untested | instant (cheat-like) |
| Tech | Start research | `ui_actions.py research <tech_key> [category]` (UI: button_technology -> card) | pass | `research_queue_idle` true -> false, card state `researching` |
| Agents | Recruit / actions | - | n/a in Lua | `create_agent` exists (free spawn, cheat) |
| Politics | Senate / party actions, marriage, adoption | - | untested | `faction:politics()` not yet explored |

Known landmines: `character:is_carrying_troops()` crashes natively (denied in the reader); after any crash
the next modded start shows `mod_question_dlg` until one clean no-mod start (handled by `launch_rome2.py`).
`action_points_remaining_percent` stayed 0 after a move and read 100 later in the same turn: not reliable
as a "has movement left" signal yet.
