# ROME II LLM AI

You play your own faction. Assign selected rivals to Codex, Claude, agy or Ollama.
This Windows development build uses the ATTILA launcher and campaign protocol.
Battle automation is outside the port.

## Start a campaign

1. Extract the entire ZIP. Keep the executable, Uninstall.exe and _internal together.
   Start Steam and sign in to your AI provider through its CLI. For local models run Ollama.
2. With ROME II closed, run **ROME II LLM AI.exe**. Check the game folder in Settings
   and use **Fix / Install Bridge**. Repeat this step after updating or switching between
   the source checkout and an installed build. The app builds the pack from your local game.
3. Pick a current, unmodded save or choose a **New** campaign from the same menu.
   New starts use Rome in Grand Campaign or Caesar in Gaul and Octavian in Imperator
   Augustus. Install the relevant campaign first. Allow several minutes for its intro.
   **Play** backs up saves and scripts and loads existing saves from a disposable copy. The app supplies its own mod list. A campaign launched directly from
   Steam won't have the bridge. Save progress under a fresh name outside the llm_test_ prefix.
4. The Codex Luna low starter watches Aedui in Grand Campaign. New starts can switch
   the starter to Arverni in Gaul or Antony in Augustus. Check the roster before Play.
   For other campaigns, scan the
   running bridge game and select living rival factions. Remove any unavailable entries.
   The launcher rejects the human faction. Save a separate profile for each campaign.
5. Attach to the running campaign if necessary. Wait until the watcher is ready before
   ending your turn. Use **Campaign Feed** for decisions, **F9** for court chat and
   the main window for peace offers. Use windowed or borderless mode for chat.
   Respond to campaign dialogs yourself. Stop the watcher before switching campaigns.

Profiles, chat, backups and memory live under %LOCALAPPDATA%\ROME II LLM AI.
To remove the bridge, close the game and launcher and run Uninstall.exe. Keep your
backups and personal data. Normal Steam launches omit the bridge mod list.

## Compatibility

Grand Campaign and fresh Caesar in Gaul starts have live readbacks. Other campaign databases are supported
where stock tables provide the relevant keys. Other DLC and arbitrary mod compatibility
remain unverified. An older Caesar in Gaul save exited before the campaign loaded.
Use a fresh save made on your current build.

Recruitment is instant at eligible settlements and charges stock prices on delivery.
Late deliveries can escape billing. The game manages construction. AI trade and peace
use simplified rules for unassigned rivals. Watched courts can answer each other's
offers. Gold gifts and payments use multiples of 100 up to 1000, with demands capped
at 500. Incoming native AI negotiations, fine-grained army management
and siege orders remain incomplete. Acknowledged attacks may have no effect.

## Source and build

See BUILD_COMMANDS.txt for the Windows release build. Run the desktop app from the
repo with the build environment's Python and `attila_llm_ai.py`. The smaller Tk
companion remains available with `python -m campaign_data.launcher.rome2 --help`.

## Docs

- `docs/agents/HANDOFF.md` - what is done, what is next (start here)
- `docs/agents/rome2/architecture.md` - how ROME II is controlled, landmines
- `docs/agents/rome2/capability_matrix.md` - per-feature status with evidence
- `docs/agents/experiment-log.md` - every live result
- `docs/agents/rome2_port_plan.md` - original phase plan (with status notes)
- `docs/agents/attila/` - ATTILA README, AGENTS and experiment log (reference)

## Quick start (dev, live test)

```
python bridge/install.py --install                 # Rome2.exe closed; adds our pack, mod list, llm_bridge/
python game_controler/launch_rome2.py --save "Arverni_test.save"   # backs up saves, loads a disposable copy
python state_reader/read.py                        # ATTILA reader against ROME II
python -m ai_agent.faction_ai.watch_turns --agent codex --model gpt-6-luna --thinking low --faction rom_aedui --player-faction rom_arverni --max-turns 1 --allow-native-diplomacy --construction native --interactive
python bridge/install.py --lua-only                # push loose Lua changes while the game runs
python bridge/install.py --uninstall               # remove pack + mod list
```

Runtime: Python 3.11+ stdlib (+ Tkinter). `tools/rome2_pack.py` reads/writes PFH4 packs (stdlib).
