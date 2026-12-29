# ROME II LLM AI

Let AI models play rival factions in **Total War: ROME II**. They plan their turns, move armies, build, recruit and make deals, and you can talk to their rulers in-game with **`F9`**. You play your own faction. Battles are not included.

Works with **Codex** (`codex`), **Claude Code** (`claude`) and **Antigravity** (`agy`) using your existing login, **Player2** (free account with daily credits), or free local models through **Ollama**.

> **Unofficial fan project.** Not affiliated with or endorsed by Creative Assembly or SEGA. *Total War* and *Total War: ROME II* are trademarks of their respective owners. This project contains no game files.

---

## Features

- **AI that plays the campaign:** each AI faction reads the live map, remembers past turns, follows a personality and gives real orders: armies, sieges, buildings, recruitment, diplomacy.
- **In-game diplomacy (`F9`):** write to an AI ruler while you play and get an in-character reply. Offers from rivals open in the game's own diplomacy window.
- **5 built-in personalities (plus your own):** *Legend of Total War*, *Cunning Trickster*, *Iron Bastion*, *Grand Diplomat* and *Relentless Warlord*.
- **Always strong rivals:** in Simple mode, the AI plays the 3 biggest factions near you by default and brings in the next biggest when one is destroyed. You can also pick exact factions yourself.
- **Automatic campaign memory:** each campaign gets its own memory, so switching campaigns or reloading an earlier turn never mixes them up.
- **Your saves stay safe:** the app loads a copy of the save you choose and backs it up first.
- **Mods:** uses the mods you enabled in the ROME II launcher and reads units, prices, settlements and maps from them. Divide et Impera is the overhaul tested so far.

### What the AI controls (and what it doesn't)

| The LLM decides | ROME II's own AI still handles |
|---|---|
| **Armies:** moving, attacking, stances, recruiting, sieges, raising, merging and disbanding, appointing generals | Tax levels |
| **Cities:** building, upgrading, repairing and demolishing | Governors and province management |
| **Diplomacy:** war, peace, trade, access, pacts and alliances, client states, and answers to offers | Edicts, research, agents, character skills, family and politics |

During an LLM faction's turn, ROME II's own AI still runs its normal phase for that faction, but its armies are frozen and its outgoing diplomacy is locked. It can still spend some gold on its own management.

---

## Quick Start

You need Windows 10 or 11, ROME II on Steam, and one AI app that is installed and signed in.

1. **Extract** the whole ZIP into a new folder. Start Steam and sign in.
2. **Open** `ROME II LLM AI.exe`.
3. **Set up once:** with ROME II closed, click **Set up**. Do it again after an update or when you change mods.
4. **Play:** pick your AI app, how many rivals you want and how they should behave, then click the big button.

The campaign has to be started from this app, because it loads the bridge. A campaign started directly from Steam cannot be attached. Use windowed or borderless mode for the `F9` chat, and save your progress under your own name.

**Advanced** (top right) opens the full controls: new campaigns, exact factions, a model and personality per faction, prompts, memory and all settings.

More help: [Getting Started](docs/humans/GETTING_STARTED.md) · [User Guide](docs/humans/USER_GUIDE.md) · [FAQ](docs/humans/FAQ.md) · [How it works](docs/humans/HOW_IT_WORKS.html) (interactive map, open it in your browser)

---

## Safety & Privacy

- **Game hook:** the bridge includes a small native helper DLL, built from the source in `bridge/native/`. It runs inside the game, so **antivirus software may flag it**. It checks the exact game version before it enables anything and never connects to the internet.
- **Your data:** your chosen AI receives campaign summaries, memory, custom instructions and diplomacy messages. Avoid personal information in prompts and chat.
- **Files:** profiles, chat, backups and memory live under `%LOCALAPPDATA%\ROME II LLM AI`. The app never edits mod files or your launcher choices.
- **Uninstall:** close the game and the app, then run `Uninstall.exe`.
- **Single-player only.** You are responsible for following your AI provider's terms of use.

---

## Known Limitations

- **Campaigns tested:** Grand Campaign, Imperator Augustus and new Caesar in Gaul starts. One older Caesar in Gaul save closed the game while loading.
- **Game version:** the native helper supports the April 2026 Steam build. GOG and Epic versions are untested.
- **Not there yet:** rivals cannot hire mercenaries, and fleets cannot recruit or merge units.
- **After a crash** the app first starts the game once without mods for about a minute, then loads your campaign.
- **If the app closes unexpectedly** while it runs your rivals, restart the game before playing on.
- **Usage limits:** when your AI plan reaches its limit, ROME II's own AI plays those rivals until it resets.

**Measured End Turn times** (Dec 2026, one PC): 2 LLM factions with `gpt-6.1-terra` low took 54 s on average and 77 s at most over 30 turns of the Grand Campaign, while filming.

---

## Source and build

See `BUILD_COMMANDS.txt` for the Windows release build. To run from source, build the native helper once
with `python bridge/native/build.py` (needs Visual Studio C++ Build Tools and a Windows SDK), then start
`python attila_llm_ai.py`. The ROME II folder is found through Steam; set `ROME2_GAME_ROOT` to override it.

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
