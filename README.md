# total-war-rome2-llm-ai

Port of the ATTILA LLM AI project (`C:\Users\dujme\Desktop\total_war_smart_ai`) to **Total War: ROME II**.
The human plays their own faction; LLMs (claude / codex / agy / Ollama) play selected rival AI factions.

The campaign watcher runs the ATTILA reader/writer protocol through a ROME II Lua bridge.
The single-, two- and three-faction five-turn runs completed with Codex Luna low. Movement, local
settlement recruitment and raising a new army have live readbacks. Reinstall the pack
after updating to enable real recruitment charges. Some late deliveries can escape billing. See the [capability
matrix](docs/agents/rome2/capability_matrix.md) for limits. This is a development build.

## Play with rival courts

Use Windows, Python 3.11+ with Tkinter, Steam, and a signed-in Codex CLI. Run these commands
from the repository root. Start with ROME II closed and a separate test save.

```powershell
python bridge/install.py --install
python game_controler/launch_rome2.py --list-saves
python -m campaign_data.launcher.rome2 --save "Arverni_test.save" --list-factions
python -m campaign_data.launcher.rome2 --profile gaul --factions rom_aedui rom_sequani
```

Replace the filename and rivals with yours. The first launcher command backs up your
campaign data and loads a disposable copy with the bridge enabled. The second attaches
to the running game. Use a distinct profile per campaign. The companion remembers the
factions, model, court messages and memory under `campaign_data/launcher/profiles/rome2`.
On the next launch use `--save "your.save" --profile gaul`. Save your progress in game
under a fresh name outside the `llm_test_` prefix. Loading the original again starts a
new copy. The bridge overrides the campaign script entry point, so avoid other script mods.

The default is Codex `gpt-6-luna` with low reasoning. Override it with `--agent`, `--model`
and `--thinking`. Append `--check` to validate your selection without model calls.
Wait for the watcher to arm before ending your turn. **F9** opens the selected court's chat.
Messages are dialogue. The companion has separate buttons for pending peace offers.
Use windowed or borderless mode for the overlay. Handle game dialogs yourself during play.
Stop the watcher before switching campaigns. To remove the bridge, close ROME II and run
`python bridge/install.py --uninstall`.

The companion and peace controls are experimental. Recruitment uses an instant settlement
grant with a session-only AI budget. The game treasury remains under native control. Native
AI also handles construction. Full treaty negotiation, army management and sieges remain
incomplete. Battle control is outside this port.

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
