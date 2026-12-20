Work in C:\Users\dujme\Desktop\total_war_smart_ai on feature/llm-plays-battles. Nothing of the LLM battle loop is committed yet; preserve all uncommitted changes and do not commit unless asked.

Read AGENTS.md, TODO_battles.txt, docs/agents/battle_llm_loop.md, docs/agents/HOW_TO_RUN_BATTLE_LIVE_TESTS.md (Step 3d) and the 19-20 Dec entries of docs/agents/experiment-log.md.

State: LLMs command a live ATTILA battle from an ASCII map (officer Sonnet low every 3 s + general/planner Sonnet medium). Mirror battle on very hard: 2 wins in 2 valid runs (planner2, planner4).

Working style the user wants:
- LLM control, not Python control. No unrequested logic, no tactic rules; game facts are OK. Keep it simple.
- Short TODO bullets. Don't run live battles unless asked. Use haiku for cheap tests unless a model is named.
- Tests: only `python -m unittest tests.test_battle_planner tests.test_battle_prompt tests.test_line_orders`.
- Log every real live result in the experiment log; never invent results.
- Live rules: one Attila, launch via run_ascii --launch, protected files must stay unchanged, no screenshots/clicking/.bat.

Open question from the user (20 Dec): keep the current setup (officer + general). Next candidates:
1. A/B test the strategy facts in docs/agents/battle_strategy_facts.md (not wired yet).
2. Whether to show where enemy units are heading / predict where they end up (only `coming:` exists now).
3. Missing game fact: enemy archers walk back behind their infantry when approached (seen in planner4).
