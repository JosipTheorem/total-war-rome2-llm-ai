# Experiment log (ROME II)

Only real results. Mark each entry offline / static / in-game.

## 2026-12-20 - Phase 1 survey (static, nothing launched)

- Cloned repo, read the ATTILA reference. Wrote `tools/rome2_pack.py` (stdlib PFH4 reader).
- Static: listed and extracted stock Lua from `data.pack`, `data_rome2.pack`, `gaul.pack`,
  `greeks.pack` into `research/rome2/extracted/` (gitignored). Found `lua_scripts/all_scripted.lua`,
  `episodicscripting.lua`, `events.lua`, and all campaign `scripting.lua` entry points.
- Static: Rome II `empire.retail.dll` has the same Lua stdlib and command-line help strings as ATTILA.
- Survey and recommendation: `docs/agents/rome2/online_survey.md`.
