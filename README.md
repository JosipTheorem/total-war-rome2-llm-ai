# total-war-rome2-llm-ai

LLM-controlled campaign (and later battle) play for Total War: ROME II (Emperor Edition),
ported from the ATTILA project in `total_war_smart_ai`.

Status: Phases 1-2 done (pack mod loads, Lua file IO and 1 s poll loop proven in game). Phase 3 next.
See `docs/agents/rome2_port_plan.md` for the full plan and `docs/agents/experiment-log.md`
for what has actually been verified.

Runtime: Python 3.11+ stdlib (+ Tkinter) only.

## Tools

- `python tools/rome2_pack.py list <pack> [--filter .lua]` - read-only PFH4 pack lister.
- `python tools/rome2_pack.py extract <pack> <out_dir> [--filter ...]` - extract for research
  (output goes to `research/rome2/extracted/`, which is gitignored).
