# Handoff: ATTILA LLM AI -> Total War: ROME II

Paste the block below into a new agent session (working directory `C:\Users\dujme\Desktop\total_war_rome2_ai`).

---

You are continuing the port of the ATTILA LLM AI project to Total War: ROME II.

**Repo:** `C:\Users\dujme\Desktop\total_war_rome2_ai` (GitHub `JosipTheorem/total-war-rome2-llm-ai`, branch
`main`; commit with short titles only, push, never force-push). **ATTILA reference (read-only):**
`C:\Users\dujme\Desktop\total_war_smart_ai`. **Game:** ROME II Steam,
`D:\SteamLibrary\steamapps\common\Total War Rome II`, build 2026-04-02.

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

## Resume here after the December 23 evening stop

Code shipped in v0.1.3 at 51e438a. Check git status -sb and git log -3
first, preserve anything newer. Read the last four experiment-log sections
and matrix A. ATTILA reference remains read-only. No reset or force push.

**Shutdown state.** No Rome2.exe at the final check. The packaged worker
reinstalled the standard bridge and passed six preflight checks with no
ROME2_AI_DATA_DIR override. Removed the separate DEI test mod list. Seven
saves and preferences matched this session's SHA-256 baseline. The CA
launcher metadata changed later for ATTILA only. Preserve that newer file.
Never restore a historical backup over current files.

**Evidence.** Luna Low controlled two rivals in each fresh campaign.
Rome T1–5 Aedui/Carnutes, Gaul T1–6 Arverni/Suebi, Augustus T1–6
Antony/Egypt. All 34 releases completed and observer snapshots reached
T6/T7/T7 with zero pending. The observer made peace to avoid battles.
Rome ran before combined deals were enabled. The trade+pact+123 test was
direct via writer, after unhook. Gaul ran before terrain and stance checks.
Augustus used static routing. Egypt 62 captured Ammonium and Augila.
The 306-test command is in BUILD_COMMANDS.txt. The legacy ATTILA installer
suite is separate and refused a foreign DLL. Never replace that DLL.

**Next work in order**

1. Finish the v0.1.3 packaged campaign test. Only installation and preflight,
   ZIP CRC and embedded files have been verified on this release. Use a
   fresh backup and isolated profile. Reload a newly made compatible disposable
   campaign, compare turn, ownership, army IDs and rosters, treasury, pending
   orders and court memory. Arm a rival, stop and verify movement, end-turn
   release, listener stop and debug_hooks pending_count 0. No automatic
   restoration over newer saves. The launcher now chooses an unused suffix.
2. Exercise settlement fallback delivery and interrupted-save recovery in
   game. Most recent Luna recruits went through the provincial queue. Lua
   tests cover partial and late settlement deliveries. The ledger expires
   after the next round and infers delivery from unit counts. Verify a real
   save/load and partial army creation followed by failed appointment,
   including duplicate rejection and exact balances. Refresh before retries.
3. No safe bilateral treaty-break call found. ATTILA Venice T27 vs Milan
   used cm.force_break_* for pact and alliances. Keep ROME II cancellation
   and dependent war disabled until independent evidence. NEVER resubmit
   established terms to the negotiation builder (two historical exits).
   Preserve build guards. Test both parties, unrelated terms, failure,
   replay, generic alliance alias and same-turn war. Current bundles support
   trade + pact and payment. Arbitrary terms, tributary proposals, blocking
   outgoing CAI and immediate handling of unsolicited offers remain gaps.
4. Repeat long runs with final code. Check terrain-based staging, camp,
   ambush and raid with movement available, siege continuation, stuck moves,
   popup handling, real commander failure and cleanup. Cross-check finance
   against recurring income and expenses. Regional taxes are only one part.
   Aksum-only experiment checkpoints are outside routine gameplay.
5. DEI is a separate fresh-start smoke test only. See log for pack order.
   Use native_recruitment_only=true in the isolated generated config before
   boot. It disables local grants and create_force, and hides stock army
   caps. Never assume the launcher's normal profile enables DEI or its guard.
   Verify manpower, restrictions, pricing, caps, diplomacy, holds and reload.
   Do not use vanilla saves. Do not edit the normal mod list or Workshop packs.

**Local evidence only.** C:\Users\dujme\Documents\Codex\2026-12-23\i-s\work
contains grand, gaul and aug snapshots, events, prompts, latest_autosave.save,
dei_state.json and logs. Review any helper before adapting. Historical PIDs,
paths, close/restore logic and backups are unsafe to reuse. The Gaul and
Augustus autosaves have not yet been reloaded. Do not commit any of this.
Use an isolated ROME2_AI_DATA_DIR, launch_rome2.py or the packaged worker.
No Computer Use, mouse, screenshots, batch files or battle orders. Stop
watchers and verify release before reload or campaign changes. Restore normal
packaged config afterwards. Commit short titles to main and push regularly.

## Dev loop cheat sheet

```
python bridge/install.py --install                    # game closed
python game_controler/launch_rome2.py --save "Arverni_test.save"
python bridge/install.py --lua-only                   # live Lua update (not the pack core)
python bridge/client.py ping | api | state | events   # ROME II-native ops
python bridge/client.py debug_hooks                   # hook counts; one writer per session
python state_reader/read.py ; python state_writer/write.py --action-json '{...}' --turn-phase immediate --wait
python bridge/ui_tool.py dump <path> --depth 3 --visible
type "D:\SteamLibrary\steamapps\common\Total War Rome II\llm_bridge\attila_log.txt"   # ATTILA Lua output
```

Ending the human turn in tests: `python -c "import sys; sys.path.insert(0,'.'); from bridge.client import
request; print(request('cmd','name=end_turn'))"` (close `unit_exchange`/event windows first, see
`bridge/ui_actions.py`). After a dirty session (repeated `boot_attila force=1`, crash) restart the game.
