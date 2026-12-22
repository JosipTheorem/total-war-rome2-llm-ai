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
   `bridge/lua/live/rome2_native.lua` (stand-in for ATTILA's native DLL). The core autoboots them once per
   session. `python state_reader/read.py` and `python state_writer/write.py` work against ROME II.
4. ATTILA turn hold works on ROME II, and ATTILA's `watch_turns` played one full `rom_aedui` turn with
   `claude` (6 valid orders, executed, released, exit 0). Held AI armies can be moved.
5. Launcher safety: user saves backed up, disposable `llm_test_*` save, automatic recovery from the
   "suspicious mod" dialog after crashes / forced kills.
6. Extra ROME II tools: API dump (`bridge/client.py api`), ROME II-native reader/commands, UI reader/clicker
   (`bridge/ui_tool.py`, `bridge/ui_actions.py`) with verified flows for recruitment, research, events, AI
   offers to the player, pre-battle autoresolve and battle results (human faction UI only).

## Current status and remaining campaign work

Process checks and one-, two- and three-rival five-turn blocks passed with Codex
gpt-6-luna low. See experiment-log through packaged Imperator Augustus 0.1.1. Battles are excluded by user request.
The last test session is closed and its backup restored. See README for the player launcher.

The extracted Windows worker completed five Iceni turns with 9/9 deliveries
billed after replacing the Lua time deadline. The game now points at the installed
app data folder. Reinstall the bridge when switching to source. Recheck backup
hashes after Steam finishes syncing. Verify campaign ID on reload in the next session.

1. Verify short attack approaches and occupied-town protection in fresh holds.
   luna8 confirmed entry and movement out. Check attack outcomes and the test observer guard.
2. Paid trade and gifts passed. The bridge asks a watched recipient before publishing.
   Verify spontaneous multi-court deals. Implement incoming native AI offers, wider terms
   and native evaluation. Keep explicit player consent.
3. Local recruitment and automatic-general army creation work. Explicit rosters and
   real treasury deductions work via generated incidents. Test delayed charges and field recruitment.
4. Construction, repair, merge, transfer, disband, general selection and siege orders
   remain unresolved. The human UI cannot target rival factions.
5. Exercise launcher profile persistence, F9 chat and peace buttons interactively
   only if user restrictions allow it.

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
