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
3. Pick a current save or choose a **New** campaign from the same menu.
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
   ending your turn. Use **Campaign Feed** for decisions and **F9** for court chat.
   Rivals' offers open in the game's diplomacy window. A peace offer that finds the
   window busy waits in the main window of the app. Use windowed or borderless mode for chat.
   Respond to campaign dialogs yourself. Stop the watcher before switching campaigns.

Profiles, chat, backups and memory live under %LOCALAPPDATA%\ROME II LLM AI.
To remove the bridge, close the game and launcher and run Uninstall.exe. Keep your
backups and personal data. Normal Steam launches omit the bridge mod list.

## Compatibility

Grand Campaign, Imperator Augustus and fresh Caesar in Gaul starts have live readbacks.
An older Caesar in Gaul save exited before the campaign loaded. Use a fresh save made
on your current build.

For mods, set **Game mods** to `launcher` in Settings and click **Fix / Install Bridge**.
The app loads the mods you enabled in the ROME II launcher and reads units, prices,
settlements and maps from them. It never edits mod files or your launcher choices.
Use saves made with the same mods. Recruitment, new armies and construction go through
the game's own rules, so a mod's prices and army limits apply. Divide et Impera is the
overhaul tested so far.

The native bridge targets the April 2026 Steam build of empire.retail.dll.
It checks the game binary before using native orders. The launcher can give
rivals construction control. They can queue repairs, upgrades and demolition of secondary buildings, recruit
from the provincial pool, reorganize land units, replace non-leader generals
and order sieges. A new army can keep its
automatically assigned general or pay for a replacement. The pool and price
can change during creation. Check the army before retrying an appointment.
The settlement fallback tracks per-unit charges through the following round.
Unresolved deliveries expire after that window. After an appointment failure,
inspect the army and use appoint_general. Repeat raises at the same settlement
are blocked for the rest of that turn.
Orders can fail because of movement, terrain, queues or campaign rules.

AI rivals can propose trade, peace, non-aggression pacts and defensive or
military alliances, plus mutual military access. Trade, access and one pact or
alliance can be combined, with one payment. Cultures that can take subjects may
ask for a client state or satrapy.
Watched courts decide proposals from other watched courts and from you. The
game waits a few seconds while the court thinks. It refuses payment by
instalments. The game evaluates proposals to unassigned rivals.
While watching, the game's own AI cannot start wars or send offers for a watched
rival. Stopping the watcher or loading the save undoes this. The mod also
temporarily redirects the game’s AI deal response in memory. It declines unsolicited AI proposals to watched rivals and passes
the terms to their next briefing for counteroffers. Stop the watcher before
changing campaigns. Restart the game if the watcher exits unexpectedly.
Offers to you always need your consent, or your automatic diplomacy setting. Rivals can also cancel pacts and alliances.

The three tested campaigns use static movement grids from the local stock pack.
These show land and sea routes. Forest, climate and temporary obstacles are
not included. Regional taxes are a partial revenue figure. Full recurring
income and expenditure remain unavailable.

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
