# Project working conventions (ROME II port)

- Goal: the ATTILA project, cloned into this repo, running on Total War: ROME II. The human plays their
  faction; LLMs play selected rival AI factions during their turns. Do NOT build bots for the human faction.
- Change the game-control layer (bridge/, attila_compat, rome2_native, ROME II paths) and keep the ATTILA
  Python layer working through the same state_reader/state_writer file protocol. Adapt ATTILA Python only
  where something is ATTILA-specific (exe name, app id, game root, wording).
- Start with `docs/agents/HANDOFF.md`, then `docs/agents/rome2/architecture.md`,
  `docs/agents/rome2/capability_matrix.md`, `docs/agents/experiment-log.md`. ATTILA's own docs are in
  `docs/agents/attila/` and `docs/agents/*.md` (HOW_TO_RUN_LIVE_TESTS, architecture).
- Target: ROME II Emperor Edition, Steam build (empire.retail.dll PE timestamp 2026-04-02 07:52 UTC),
  install found by `game_controler/rome2_paths.py`.
- Reference (read-only): the ATTILA repo `total-war-attila-llm-ai`. Never modify it from here.
- Runtime code: Python 3.11+ stdlib + Tkinter only.
- Separate documented API, offline tests and real in-game tests. Never invent telemetry, faction keys, offsets
  or passing results. Record every live result in `docs/agents/experiment-log.md`.
- Never commit extracted game files, packs, saves or dumps (see `.gitignore`).
- Live tests: `game_controler/launch_rome2.py` (disposable save copy, user data backup, crash recovery).
  Verify by readback. No Computer Use, no screenshots, no mouse, no `.bat` files.
- Probe the running game (`python bridge/install.py --lua-only` + bridge ops); restart only when the pack core
  changes or the session is dirty (see landmines in architecture.md).
- Install into the game additively and reversibly; never overwrite stock or third-party packs.
- Commits: short title only, no body. Push to `main`, never force-push.

## How we work

- Simple, elegant code. Fix the cause with the smallest change. No bloat.
- Prompts for the LLM rulers give information, not orders, so they think for themselves. Orders are rare exceptions.
- When a prompt causes a problem, reword or cut what is there. Add text only when really needed, never blocks of it.
- Prove changes in the real game. Run unit tests only when asked.
