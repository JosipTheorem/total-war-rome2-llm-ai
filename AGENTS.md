# Project working conventions (ROME II port)

- Target: Total War: ROME II Emperor Edition, Steam build (empire.retail.dll PE timestamp 2026-04-02 07:52 UTC).
- Reference implementation (read-only): `C:\Users\dujme\Desktop\total_war_smart_ai` (ATTILA). Copy and adapt; never modify it from here.
- Follow `docs/agents/rome2_port_plan.md` one phase at a time; record real results in `docs/agents/experiment-log.md`.
- Runtime code: Python 3.11+ stdlib + Tkinter only.
- Separate documented API, offline tests and real in-game tests. Never invent telemetry, faction keys, offsets or passing results.
- Never commit extracted game files, packs, saves or dumps (see `.gitignore`).
- Live tests: disposable save copy, back up and restore user saves/mod lists, verify by readback. No Computer Use, no `.bat` files.
- Install into the game additively and reversibly; never overwrite stock or third-party packs.
- Commits: short title only, no body. Push to `main`, never force-push.
