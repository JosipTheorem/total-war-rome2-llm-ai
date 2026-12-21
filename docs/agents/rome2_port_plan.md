# Rome II port plan (for the implementing agent)

> **Status and corrections (2026-12-21)** - read `docs/agents/HANDOFF.md` first.
> - Direction changed by the user: the whole ATTILA project is cloned into this repo and ATTILA's own
>   state_reader/state_writer Lua runs on ROME II through `bridge/lua/live/attila_compat.lua`. Phases 6-7
>   are therefore "adapt the cloned ATTILA code", not "write a new AI layer". The repo is separate, so the
>   "game switch inside the ATTILA repo" rule below no longer applies; the ATTILA repo is read-only reference.
> - Unknown 1 solved: a mod-type pack listed in a mod list file passed on the `Rome2.exe` command line
>   (`game_startup_mode campaign_load <save> ; llm_bridge_mods.txt;`) is loaded. No user.script needed.
> - Unknown 2 solved: campaign Lua has `io`, `os`, `package.loadlib`, `debug` (but no `math.huge`).
> - Unknown 3: twdll's ROME II support is frozen; not needed so far (pure Lua + compat layer).
> - Unknown 4: real API surface dumped live (`python bridge/client.py api`); see architecture.md.
> - Phases 1-4 done (with UI-driven extras); Phase 5 (native) still open for diplomacy/construction;
>   Phase 6 partially done via ATTILA's watch_turns (1 turn); Phases 7-8 not started.

Goal: give Total War: ROME II (Emperor Edition) the same LLM-controlled campaign (and later battle) capability that this repo already has for ATTILA: a file-IPC bridge into the running game, a turn-planning AI layer, a launcher, and tests.

Read first: `AGENTS.md`, `docs/agents/architecture.md`, `docs/agents/HOW_TO_RUN_LIVE_TESTS.md`, `docs/agents/experiment-log.md`. All repo rules still apply (stdlib + Tkinter runtime only, never invent telemetry or "passing" results, live tests use disposable saves with backups, no Computer Use, no `.bat` files, model output is data and never code).

## Repository and commits

- The Rome II work lives in its own repo: https://github.com/JosipTheorem/total-war-rome2-llm-ai
- Clone it to `C:\Users\dujme\Desktop\total_war_rome2_ai` (if the folder already exists, check it first instead of re-cloning) and work there. Treat `C:\Users\dujme\Desktop\total_war_smart_ai` as the read-only ATTILA reference to copy and adapt from.
- Commit as you go, after each working step. Commit messages: a short title only (a few words, e.g. `add rome2 launcher`), **no description/body**. Do not add long titles.
- The repo is private. Pushing is allowed: push to the repo's default branch after commits. Never force-push. Do not commit secrets, saves, extracted game files (packs, dumped scripts) or anything large from the Rome II install; keep those out via `.gitignore`.

Hard rule for this port: **do not modify or break the ATTILA path.** Add Rome II alongside it (a `game` switch), and keep `python -m unittest discover -s tests -v` green for ATTILA at every step.

---

## 0. What is already known (inspected 2026-12-20, nothing launched yet)

Rome II install: `D:\SteamLibrary\steamapps\common\Total War Rome II`
ATTILA install (for comparison): `D:\SteamLibrary\steamapps\common\Total War Attila`

Verified by reading the files:

| Fact | Rome II | ATTILA |
|---|---|---|
| Layout | tiny `Rome2.exe` (865 KB) + `empire.retail.dll` (28.7 MB) | `Attila.exe` + `empire.retail.dll` (32.2 MB) |
| `empire.retail.dll` PE | PE32, i386 (**32-bit x86**), image base `0x10000000` | same |
| Build timestamp in PE header | 2026-04-02 07:52 UTC | 2026-04-02 07:15 UTC |
| Lua | the DLL contains a `Lua 5.1` string and `S/scripting.lua` | Lua 5.1 |
| Script-extender loader in game root | **none** (no `dinput8.dll`, no `TWASE/` folder) | `dinput8.dll` + `TWASE/TWASE.dll` + `state_writer.dll` |
| Campaigns in `data/campaigns` | `main_rome`, `main_gaul`, `main_greek`, `main_emperor`, `prologue_01..03`, each with only `startpos.esf` | n/a |
| User data | `%APPDATA%\The Creative Assembly\Rome2\` (`save_games`, `scripts`, `logs`, ...) | `...\Attila\` |
| `used_mods.txt` / `user.script.txt` | string not found in plain ASCII in the DLL, so the mod-loading mechanism is **unknown** | `used_mods.txt` in game root |

Consequences:
- Same engine family, same bitness, same image base: the *approach* (x86 DLL injected into the same process, calling into `empire.retail.dll`) carries over.
- **None of the 78 hard-coded RVAs in `state_writer/native/state_writer.cpp` can be reused.** I compared the 24 bytes at each ATTILA RVA against the Rome II DLL: no function sits at the same address, and the few short-prologue "hits" are at unrelated addresses (generic prologues, almost certainly false positives). Every function must be found again, ideally by pattern scan, not a hard-coded RVA.
- The Rome II build is current (2026 timestamp), so old community offsets from forum posts or old tools may not match this build. Treat all online offsets as hints to verify, never as truth.

Unknowns the plan must resolve (do not guess):
1. How Rome II loads a campaign script mod (pack in `data/`, `user.script.txt`, `scripts` folder in AppData, or something else).
2. Whether pure Lua in a Rome II campaign script can use `io.open`/`os` (the ATTILA state_reader does file IPC from Lua).
3. Whether a script extender (twdll or similar) works on the current Rome II build.
4. Which Rome II Lua model/UI API calls exist and behave like ATTILA's.

---

## Phase 1 - Survey what already exists online (do this before writing code)

Deliverable: `docs/agents/rome2/online_survey.md`. For every item say: what it is, license, last update, which Rome II build it targets, and **whether you verified it works on this install**. Mark unverified claims as unverified.

Candidates to evaluate (search for more; do not stop at this list):
- `bukowa/twdll` - C++ script extender DLL for Rome II (calls into game Lua from a DLL).
- `bukowa/ConsulScriptum` - scripting/debug console, lists Rome II as "very stable", ATTILA as experimental. Its docs: https://bukowa.github.io/ConsulScriptum/
- `bukowa/twr2docs` - community docs of Rome II files and scripting.
- `rfuzzo/TWASE` - the ATTILA extender this repo already builds on; check whether it has a Rome II branch or equivalent.
- Official Rome II Assembly Kit (Steam Tools) and its script documentation; CA's Rome II campaign script docs (Lua model/events API).
- Pack tools: RPFM, PFM, `twpack`, to read/write `.pack` files and extract the stock campaign scripts and UI layouts.
- TWC / Reddit / Steam Workshop mods that read or drive campaign state, Cheat Engine tables for Rome II, any open-source "AI plays Total War" projects.
- Existing Rome II Lua dumps (`campaign_script_*`, `scripting.lua`, `lib_*` files) to learn the real API surface.

Exit criteria: a ranked list "use as-is / adapt / learn from only / useless", plus a recommendation for the Phase 3 approach (use twdll or ConsulScriptum as the loader vs. build our own `dinput8` proxy vs. pure Lua only).

## Phase 2 - Safe environment and a hello-world inside the game

Do this with the user's Rome II install, but never touch their real saves.
1. Back up `%APPDATA%\The Creative Assembly\Rome2\` (saves, scripts, profiles) and the game root files that will change. Document the restore steps.
2. Extract stock campaign scripts from the packs (use a Phase 1 tool) into `research/rome2/` (generated, gitignored if large, never redistributed).
3. Figure out the mod-loading mechanism (Unknown 1). Build the smallest possible mod that prints a line to a file or log on campaign load.
4. Create a disposable campaign save (a few turns into `main_rome` or `main_emperor`) to use for all tests.
5. Add `game_controler` support to launch Rome II into Continue/load mode (Steam root auto-detect for `Total War Rome II`, `steam_appid.txt` check, readiness verification). Mirror `start_game_continue/` but behind a game switch.

Exit criteria: scripted launch of a disposable save, a mod line written to a file proving our Lua ran, and the log/crash locations documented. Record in `docs/agents/experiment-log.md`.

## Phase 3 - Read-only state bridge (pure Lua first)

Port `state_reader/` to Rome II. Prefer pure Lua; avoid the DLL until a feature truly needs it.
1. Answer Unknown 2: can the script do file IO? If not, evaluate the loader chosen in Phase 1 for IO.
2. Discover the real API surface by calling candidate functions defensively (pcall) and logging results. Do not assume ATTILA calls exist. Keep the ATTILA rule in mind that some getters crash after AI battles; expect Rome II to have its own landmines, and log every crash with the last called getter.
3. Emit the same JSON shape the Python side already consumes where possible (factions, regions/provinces, settlements, characters, military forces, units, treasury, diplomacy, buildings, techs). Where Rome II differs (provinces with 3 regions, no hordes/migration, family tree, Senate/politics, legions and navies, agents, civil war, sea trade), add fields rather than renaming existing ones.
4. Request/response through plain files, same UUID handshake as `request.txt` -> `state.json`.

Exit criteria: `read.py`-style Python call returns a full snapshot from the running game, compared field by field against what the game UI shows (readback truth, no invented numbers).

## Phase 4 - Command executor (pure Lua first), then test EVERY aspect

Port `state_writer/` command execution. For each capability below: implement, test live on the disposable save, verify by reading the state back, and record the result (pass / fail / crash / not available) in a matrix in `docs/agents/rome2/capability_matrix.md`. Never mark something passing without readback evidence.

Capabilities (use ATTILA's list as the checklist, add Rome II specifics):
- Turn flow: detect player turn / AI turn, hold and release a faction turn, safe End Turn, popup/dilemma/diplomacy/battle-result handlers.
- Movement: move army/navy/agent, stances, attack, besiege, garrison, embark/disembark, naval transport.
- Recruitment: land units, naval units, mercenaries, replenish, disband, merge, transfer between forces, raise new armies/fleets.
- Economy: construct/demolish/repair buildings, taxes/policy, tech research, treasury changes, recurring finance.
- Politics and characters (Rome II specific): agents (champion/dignitary/spy) recruit and actions, ranks and skills, traits, family/marriage/adoption, Senate/factions/political power, civil war, assassination, governors/rulers.
- Diplomacy: all treaty types, query what is possible, offers sent to and from the AI, responses.
- Sieges and battles: initiate siege, equipment, assault, autoresolve, handle pre-battle and results popups.
- Save/load and mod safety.

Exit criteria: a capability matrix with a status for every row and a reproducible test command for each pass.

## Phase 5 - Native DLL layer (only for what pure Lua cannot do)

Only start this after Phases 3-4 show which capabilities genuinely need native code (ATTILA needed it for diplomacy hooks, recruitment, siege orchestration, finance, force exchange).
1. Choose the injection approach from the Phase 1 recommendation (twdll / ConsulScriptum / own `dinput8` proxy). Keep the existing safe-install principles from `state_writer/install.py` (additive, backed up, uninstall path, no overwriting third-party files).
2. Replace hard-coded RVAs with **signature (AOB) scanning plus prologue verification**, so a future patch does not silently break it. Resolve the Lua C API first (`lua_gettop`, `lua_pushstring`, `lua_pushcclosure`, `lua_tolstring`, `lua_touserdata`, `lua_createtable`, `lua_setfield`, ...). Note: ATTILA's `lua_Number` is a 32-bit float; check Rome II before pushing numbers.
3. Re-find the other engine functions one feature at a time, in order of value: diplomacy negotiation, recruitment, force exchange/disband/merge, siege, finance. For each: static analysis, a read-only probe first, then a write.
4. Every native function needs a prologue check that disables the feature (not the game) on mismatch, and an offline test of the install/PE-validation logic like the existing tests.
5. Document every verified address with the build timestamp it was verified against.

Exit criteria: each native feature has a live test with readback and a documented failure mode.

## Phase 6 - AI layer port

Add a `game` setting (`attila` | `rome2`) rather than forking `ai_agent/`.
1. `faction_ai/config.py`: game root detection, paths, faction key sources.
2. Briefing/state to prompt: Rome II specific mechanics and wording (provinces and regions, no hordes, legion/fleet limits, agents, politics, civil war, family). Keep the prompt contract: model output is JSON data only, validated by the executor.
3. Rebuild generated data for Rome II: faction list and lore, `terrain_map.py` equivalent (region adjacency, sea/land pathing), building and unit tables read from the game's own data (extract from packs or read live), never invented.
4. `run_turn.py` / `watch_turns.py`: confirm the turn-hold and mid-turn execution pattern works with Rome II's event names; adapt.
5. Memory, diplomacy chat, imperial scaling: reuse as-is where they only depend on the JSON.

Exit criteria: one real CLI-model (`claude`, `codex`, or `agy`) plays 5 turns of a disposable save with executed orders verified by readback, following `HOW_TO_RUN_LIVE_TESTS.md`.

## Phase 7 - Launcher, installer, docs, tests

- Desktop launcher profiles for Rome II (game root, campaign list, factions), overlay hotkey check.
- Installer: Rome II install/uninstall that is additive and reversible; same safety checks as ATTILA.
- Offline unit tests for everything that does not need the game (PE/signature logic, JSON schemas, executor validation, config detection). Run targeted test files while developing, the full suite before finishing.
- Docs: `docs/agents/rome2/` for architecture and live-test notes; a short `docs/humans/` guide when it works.

## Phase 8 - Battle control (last)

Port `battle_bridge/` only after campaign control is solid. Start with a survey of Rome II's battle scripting (Phase 1 material), then spec files and the ASCII-field prompt work already in `battle_bridge/` and `ai_agent/battle_ai/`. Expect big differences from ATTILA in unit data and abilities.

---

## Working rules for the implementing agent

- One phase at a time. At the end of each, update `docs/agents/experiment-log.md` with real results (what ran, what the game returned, what failed) and stop for the user to review if anything is ambiguous.
- Separate **documented API**, **offline test**, and **real in-game test** in every claim.
- Probe the running game by sending commands to it; do not relaunch for every tiny change.
- If a feature crashes the game, record the exact call, disable it behind a documented guard, and move on rather than re-enabling it later.
- If something in this plan turns out wrong (including the "known" table above), correct this file.
