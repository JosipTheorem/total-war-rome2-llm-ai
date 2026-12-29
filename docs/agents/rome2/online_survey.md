# Phase 1 - Online and local survey (2026-12-20)

Legend: **verified-local** = checked against files on this machine; **doc** = read on the project's
page, not tested; **unverified** = claim not tested on this install. Nothing here was run in game yet.

## Local findings (verified-local)

Rome II root: `<Steam library>\steamapps\common\Total War Rome II`.

- Packs are `PFH4` with unencrypted indexes. `data.pack` type `0x1`, `data_rome2.pack` type `0x2`,
  `boot.pack` type `0x40` (timestamped file entries). Read with `tools/rome2_pack.py` (stdlib).
- Stock Lua lives in `data.pack` / `data_rome2.pack`:
  - `lua_scripts/all_scripted.lua` (650 bytes): requires the `export_*` trigger modules and sets
    the global `events = triggers.events`. It is required by `frontend_scripted.lua`,
    `battle_scripted.lua`, `autorun.lua` and (per twr2docs) loaded first in campaign.
  - `lua_scripts/episodicscripting.lua`: the campaign module. `OnNewSession` sets
    `game_interface = GAME(context)`; scripts use `scripting.game_interface:<method>()`.
  - `lua_scripts/events.lua`: the event callback tables (`table.insert(events.X, fn)` pattern).
  - Campaign entry points: `campaigns/main_rome/scripting.lua` (125 KB), `main_emperor`,
    `prologue_01..03` in `data.pack`; `main_gaul` in `gaul.pack`; `main_greek` in `greeks.pack`.
  - `script/_lib/lib_campaign_manager.lua` etc. (newer `cm` style, used by `main_emperor`).
- Stock scripts call `require`, `dofile`, `module(..., package.seeall)`, `debug.getinfo`, so the
  base, package and debug libraries are open in campaign Lua.
- `empire.retail.dll` contains the same Lua stdlib strings as ATTILA's (`popen`, `tmpfile`,
  `loadlib`, `LUA_PATH`, `LUA_CPATH`, `getenv`, `seeall`, `Lua 5.1`). ATTILA's campaign Lua has
  working `io`/`os` (the ATTILA state_reader depends on it). So `io.open` is **likely** available in
  Rome II too - **unverified until the Phase 2 hello-world writes a file**.
- Command line: `empire.retail.dll` contains (UTF-16) the same help strings as ATTILA for
  `game_startup_mode <battle|campaign|...>`, `campaign_load`, `mod`, `add_working_directory`.
  The ATTILA launch is `Attila.exe game_startup_mode campaign_load <save> ; used_mods.txt;` where
  `used_mods.txt` holds `mod "x.pack";` lines. The same form for `Rome2.exe` is **likely, unverified**.
- No `used_mods.txt` / `user.script.txt` in the Rome II root; the CA launcher (Electron mod manager,
  `%APPDATA%\The Creative Assembly\Launcher\launcher.log`) launched rome2 on 2026-12-20.
- The user has Rome II Workshop mods subscribed (`steamapps\workshop\content\214950`). Our launch must
  pass only our own mod list unless the user asks otherwise.

## Projects

| Project | What | License | Last update | Targets | Rank |
|---|---|---|---|---|---|
| bukowa/ConsulScriptum | Lua console + scriptum UI, a `.pack` mod (no DLL). Overrides the campaign Lua entry (`all_scripted.lua`). | GPL-3.0 (repo LICENSE; guide footer says MIT - conflicting) | v1.1.1 (guide) | Rome II "Very Stable / Full" (doc); Attila experimental | **learn from** (same hook we use; do not copy GPL code) |
| bukowa/twr2docs | Community docs of Rome II Lua loading and events | not stated | not stated | Rome II | **learn from** |
| bukowa/twdll | C++ DLL loaded via `package.loadlib(...,"luaopen_twdll")` | GPL-3.0 | 0.10.0 (2026-08-23, doc) | Now Attila; "Rome2 Support Frozen", code in `src/rome2/` | **learn from only** (its frozen Rome II offsets are hints, not truth) |
| rfuzzo/TWASE | ATTILA script extender (winmm proxy) | MIT | - | ATTILA only, requires ATTILA build 2026-04-02 | **useless for Rome II as-is**; architecture reference for Phase 5 |
| RPFM (Frodo45127) | Pack/DB editor | MIT | active | Rome II "Full" support | **use as-is** for manual inspection of DB tables (optional, not a runtime dep) |
| CA Assembly Kit (Rome II) | Official DB/map tools | CA EULA | - | Rome II | **learn from** (DB schemas); not installed here |

Doc facts worth keeping (twr2docs / ConsulScriptum, not yet tested here):
- Load stages: frontend `frontend_scripted.lua`; campaign `all_scripted.lua` then
  `campaigns/<name>/scripting.lua`; battle `battle_scripted.lua`. Lua state is not kept between stages.
- Events: `UICreated`, `NewSession`, `NewCampaignStarted`, `FirstTickAfterNewCampaignStarted`,
  `FirstTickAfterWorldCreated` (earliest safe point to touch the world; also after returning from
  battle), `WorldCreated`, `LoadingGame` (complex calls here can crash), `SavingGame`,
  `FactionTurnStart`, `FactionRoundStart`, `FactionTurnEnd`, `PanelOpenedCampaign`.
- Persistence: `game:save_named_value` / `game:load_named_value` in Saving/Loading events.
- Battle Lua API for units is not enabled by default (ConsulScriptum `/use_in_battle` is experimental).

## Recommendation for Phase 3

Pure Lua first, no DLL:
1. Ship our own mod pack (`llm_bridge_rome2.pack`, mod type) containing `lua_scripts/all_scripted.lua`
   = the stock 650-byte content + a guarded `pcall(require, "lua_scripts.llm_bridge")`.
   Conflicts with any other mod that also overrides `all_scripted.lua` (e.g. ConsulScriptum) -
   the installer must detect that.
2. Launch with our own mod list file (`mod "llm_bridge_rome2.pack";`) passed on the command line,
   mirroring ATTILA's `used_mods.txt` flow.
3. File IPC with `io.open`, same request/response handshake as ATTILA, polled from a UI timer
   or turn events. Must be proven in Phase 2.
4. Only if `io` turns out unavailable, or a capability needs engine calls Lua lacks, move to a
   native DLL (own proxy, AOB scanning) in Phase 5.

## Sources

- https://github.com/bukowa/twdll , https://bukowa.github.io/twdll/
- https://github.com/bukowa/ConsulScriptum , https://bukowa.github.io/ConsulScriptum/guide/game-compatibility ,
  .../technical-limitations , .../scripting-manual , .../battle-mode-scripting
- https://bukowa.github.io/twr2docs/ , https://bukowa.github.io/twr2docs/lua/lua_loading/
- https://github.com/rfuzzo/TWASE
- https://frodo45127.github.io/rpfm/manual/reference/supported-games.html
