# LLM battle loop (ASCII map + order lines)

Status 20 Dec 2026: the current main path for LLM-commanded battles. Live results: `experiment-log.md` (19-20 Dec entries).

## Idea (user's design, keep it simple)
- Every ~3 s an ASCII picture of the battlefield goes to an LLM; it replies with short order lines;
  Python validates and executes them. The LLM decides everything (no Python tactics).
- Game facts in the prompt are fine; tactic rules are not ("let LLMs think for themselves").

## Files
- `ai_agent/battle_ai/battle_prompt.py` - `BattleView`: map, unit rows, game facts, system prompts.
- `ai_agent/battle_ai/line_orders.py` - parses order lines -> bridge commands; formations (`form`), `face`.
- `ai_agent/battle_ai/run_ascii.py` - loop, `Planner` thread, `apply_plan`, CLI.
- `battle_bridge/specs/ascii_mirror.json` - test battle: same 8 ERE units v WRE (general, 2 spears,
  2 legio, 2 sagittarii, equites promoti), catalaunian plains.
- Tests: `tests/test_battle_prompt.py`, `tests/test_line_orders.py`, `tests/test_battle_planner.py` (~0.5 s).
  Run only these three; the full suite is ~2 min.

## Two LLMs
- **Officer** (fast loop, `--model`, Sonnet low): every 3 s; every 12 battle s (`--far-period`) before first
  contact while no visible enemy is within 250 m (`--far-m`). With a plan it may only change orders where
  the situation changed, else replies `wait`.
- **General / planner** (`--planner-model`, Sonnet medium, background thread): starts when all enemies are
  visible, then every 40 s, at first clash, and when any unit starts routing (at most once per 15 s). Replies `PLAN: ...` + order
  lines, sent at once. The officer then sees `GENERAL'S PLAN (made Ns ago)` + `Orders given: ...`.

- Every call is a fresh `claude -p` process: no history, no session saved, tools off (`--tools ""`), no MCP,
  settings, hooks, CLAUDE.md or skills (`--safe-mode`).

## What the model sees
- Map: fixed 20/40/80/160 m cells, 40x24, capitals = ours, small = enemy. Only the part with units is printed
  (+3 cells margin, real column/row numbers); inside, 3+ empty rows more than 2 rows from any unit become
  `~~ rows 08-16 empty (180 m) ~~`. Only enemies the game marks as
  seen are drawn (an attack on an unseen unit silently does nothing). Routing units do not move the map.
- Before any enemy is seen: "Enemy army deployed about N m DIR of your army".
- Unit row: type, (GENERAL), role, men, facing, `at CC,RR`, status (`fighting e 12m, b 19m` nearest
  first, within 40 m), `(-24 men, +3 kills in 20s)`, ammo, range, nearest enemy, `coming: g 60m`,
  current order with `facing X`, `forming`, `(since Ns)`; attack orders add `(since 9s, d was 32m away, now 68m)`;
  move/attack orders add `| in the way: e 80m ahead` (visible enemy within 25 m of the straight line, not in melee).
- Goal by `--role`. Attacker also gets, until first contact (40 m): "The defender stays ... When your
  units come close, its nearby units charge them."
  Defender gets, until first contact: "The attacker comes to you: its army marches at yours, and its units
  charge the first of your units they reach, from any side. Your units do not move to meet them on their own ..."
- GAME FACTS: straight-line moves, melee targeting, no clean disengage, flank/rear, archers, cavalry,
  spears, general's death.

## Orders
`A to 12,05` · `A move NE 100` · `A,B attack c` · `A,B face E` · `A,B,C form line 12,05 N`
(line, column, square, archers_front, archers_back). Every move runs. Forming units take no new orders
until in their own place (or 60 s). Engine group formations do nothing; `form` places each unit.

## Run
See HOW_TO_RUN_BATTLE_LIVE_TESTS.md Step 3d. Very hard: game prefs `battle_difficulty -2`.

## Results so far (mirror, very hard)
- planner2 WON 481 v 0 (468 s); planner3 invalid (usage limit at 257 s); planner4 WON 595 v 0 (468 s).
- Without the planner: lost or standoff (mirror_persona2, mirror_sonnet, mirror_sonnet2).

## Known problems (see TODO_battles.txt)
- Opening: infantry and cavalry sent at enemy archers right after our line reaches its stopping row.
  Enemy archers stand in front, then walk back behind their infantry (seen 175-195 s in planner4),
  so our units hit the infantry. The prompt has no fact about this.
- Cavalry lost in planner3 and planner4: officer sent it at spears / alone, and reversed the general's
  "pull back" 3 s later. "+50 kills" from javelins was read as winning the melee.
- Officer makes 70%+ of target switches; officer and general reverse each other.
- No prediction of where enemy units will end up (only `coming:` and `in the way:`). Predicting enemies that
  will cross an order's line ("g crosses in ~5s") was discussed and left for later: velocity guesses are shaky.

## Ideas waiting (user decides)
- A/B strategy facts: `battle_strategy_facts.md` (written, not wired).
- New plan as soon as the plan's orders are done; rally order; lessons after each battle;
  conditional orders.
- Rejected by user: priority ranking line, persona (flag kept), Python-made tactics.
