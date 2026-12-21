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
3. ATTILA's unmodified `state_reader` and `state_writer` Lua run on ROME II via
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

## What has to be done (in order)

1. **ATTILA-specific Python spots** (~45 hits: `Attila.exe`, app id 325610, `Total War Attila`,
   `ATTILA_GAME_ROOT`, wording in prompts/briefing): add ROME II support so `watch_turns` runs without
   `--no-process-check`, the launcher/overlay find `Rome2.exe`, and prompts/briefings say ROME II. Keep the
   ATTILA tests passing where they still apply (`python -m unittest discover -s tests -v` only when asked or
   for safety-relevant changes).
2. **Run 5-turn `watch_turns` blocks** on `rom_aedui` (then 2-3 factions) per HOW_TO_RUN_LIVE_TESTS, fixing what
   breaks: movement/attack/join_garrison via the writer for held factions (watch the ROME II quirks in
   architecture.md: no move onto foreign settlement tiles, `attack` out of reach is ignored,
   `settlement:<region>:<settlement_key>` addresses), human-side popups during AI turns
   (`--auto-battle`, `--auto-diplomacy`; ROME II panel ids are in experiment-log).
3. **Diplomacy for AI factions** (biggest gap): `propose_deal` and `faction_offers_peace_to_other_faction`
   are stubs; AI->LLM offers (`pop_incoming_offers`) are never captured; native diplomacy cannot be locked.
   Options: forced treaties (`force_make_peace`, `force_make_trade_agreement`, `force_make_vassal`) with a
   Python-side acceptance rule as an interim; real AI-evaluated negotiation needs a native route (Phase 5:
   own DLL, AOB scanning, see port plan).
4. **AI recruitment:** stand-in `recruit_unit` uses `game_interface:grant_unit` (unverified, instant, free).
   Verify live; charge the real cost with `treasury_mod` (costs from the DB `main_units` table, generated at
   install like `settlement_keys.lua`); respect recruitment slots/turns as far as possible. Also
   `raise_army` (maybe `create_force` + cost).
5. **Construction / repair, merge/transfer/disband, sieges, appoint_general:** no Lua API found; UI route works
   only for the human. Needs native work (Phase 5) or acceptable emulation; record each decision.
6. Launcher/overlay (`campaign_data/launcher/`) for ROME II profiles and the F9 chat, then docs for humans.
7. Battles (Phase 8) last.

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
