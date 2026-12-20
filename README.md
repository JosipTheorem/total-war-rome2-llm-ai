# total-war-rome2-llm-ai

LLM-controlled campaign (and later battle) play for Total War: ROME II (Emperor Edition),
ported from the ATTILA project in `total_war_smart_ai`.

Status: Phase 1 (survey) done, Phase 2 (hello-world in game) in progress.
See `docs/agents/rome2_port_plan.md` for the full plan and `docs/agents/experiment-log.md`
for what has actually been verified.

Runtime: Python 3.11+ stdlib (+ Tkinter) only.

## Tools

- `python tools/rome2_pack.py list <pack> [--filter .lua]` - read-only PFH4 pack lister.
- `python tools/rome2_pack.py extract <pack> <out_dir> [--filter ...]` - extract for research
  (output goes to `research/rome2/extracted/`, which is gitignored).
