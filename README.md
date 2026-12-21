# total-war-rome2-llm-ai

Port of the ATTILA LLM AI project (`C:\Users\dujme\Desktop\total_war_smart_ai`) to **Total War: ROME II**.
The human plays their own faction; LLMs (claude / codex / agy / Ollama) play selected rival AI factions.

The whole ATTILA project is copied here unchanged (Python AI layer, launcher, overlay, prompts, tests,
battle bridge). ROME II is controlled by running ATTILA's own `state_reader` / `state_writer` Lua inside
ROME II through a compatibility layer, so the ATTILA Python side works through the same files.

**Status (2026-12-21):** ATTILA's `watch_turns` played one full AI-faction turn (`rom_aedui`) on ROME II with
the `claude` CLI: hold -> plan -> execute -> release. Diplomacy proposals, construction, recruitment for AI
factions, sieges and army management are not ported yet. See `docs/agents/HANDOFF.md`.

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
python -m ai_agent.faction_ai.watch_turns --agent claude --faction rom_aedui --player-faction rom_arverni ^
       --max-turns 1 --no-process-check --allow-native-diplomacy --auto-battle autoresolve --auto-diplomacy decline
python bridge/install.py --lua-only                # push loose Lua changes while the game runs
python bridge/install.py --uninstall               # remove pack + mod list
```

Runtime: Python 3.11+ stdlib (+ Tkinter). `tools/rome2_pack.py` reads/writes PFH4 packs (stdlib).
