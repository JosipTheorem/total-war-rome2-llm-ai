"""Offline benchmark of three order formats with a real CLI model (no game needed).

    python -m ai_agent.battle_ai.prompt_bench --reps 7 --model haiku --thinking low

Formats, same battlefield picture:
  dirs  unnumbered map; orders "A move NE 100" / "A run N 50" / attack / halt / form
  cells numbered map; orders "A to 12,05 [run]" / attack / halt / form <shape> <col,row> <dir>
  draw  numbered map; the model redraws the map with its units where it wants them (+ attack/halt/run lines)
Every call is stateless (`claude -p`, fixed system prompt). Times come from the CLI's own JSON
(duration_api_ms = model time, wall = incl. process start). Replies: battle_bridge/runtime/prompt_bench.jsonl.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from ai_agent.battle_ai.battle_prompt import (DIRS, FORMATIONS, SYSTEM_PROMPT, SYSTEM_PROMPT_CELLS, _FORMS, _INTRO,  # noqa: E402
                                             _MAP_TEXT, BattleView)

OUT = REPO / "battle_bridge/runtime/prompt_bench.jsonl"

SYSTEMS = {
    "dirs": SYSTEM_PROMPT,
    "cells": SYSTEM_PROMPT_CELLS,
    "draw": f"""{_INTRO}

{_MAP_TEXT}

REPLY: draw the map again, same columns and rows, with the column-number line and the row numbers, and put your units (capital letters) in the cells you want them to go to. Copy enemy units, allied units, walls and gates exactly where they are. A unit you leave in its cell keeps its current order.
Below the map you may add lines (nothing else):
A,B attack c    attack enemy unit c (only enemies drawn on the map)
A halt          stop where it stands
run A,B         the drawn moves of these units are at a run""",
}


# ---------- scenarios ----------
def scenarios() -> dict[str, tuple[dict[str, Any], int, int | None]]:
    from tests.test_battle_prompt import field_state

    fight = field_state()
    opening = copy.deepcopy(fight)
    opening["tick"] = 20.0
    own = opening["alliances"][0]["armies"][1]["units"]
    for u, (x, z) in zip(own, [(-40, -260), (0, -260), (40, -260), (0, -310), (-200, -260), (200, -260)]):
        u.update(pos={"x": x, "y": 10, "z": z}, men=u["men_start"], idle=True, moving=False)
    enemy = opening["alliances"][1]["armies"][0]["units"]
    for u, (x, z, seen) in zip(enemy, [(0, 260, True), (-300, 200, False), (300, 200, False),
                                       (-20, 180, True), (30, 180, True), (320, 120, True)]):
        u.update(pos={"x": x, "y": 10, "z": z}, men=u["men_start"], seen_by=[1] if seen else [], idle=False, moving=True)
    out = {"fight": (fight, 1, 2), "opening": (opening, 1, 2)}
    siege = REPO / "battle_bridge/runtime/battle_state.json"
    if siege.exists():
        out["ravenna"] = (json.loads(siege.read_text(encoding="utf-8")), 1, None)
    return out


# ---------- parsing / scoring ----------
_UNITS = r"(all|[A-Z]{1,2}(?:\s*,\s*[A-Z]{1,2})*)"
_DIR = "(" + "|".join(sorted(DIRS, key=len, reverse=True)) + ")"
_SHAPE = "(" + "|".join(FORMATIONS) + ")"


def _clean(reply: str) -> list[str]:
    return [l.strip() for l in reply.replace("```", "").splitlines() if l.strip()]


def _units_ok(sel: str, view: BattleView) -> bool:
    own = {k for k, v in view.ids.items() if k.isupper()}
    return sel == "all" or all(s.strip() in own for s in sel.split(","))


def _visible_enemy(lab: str, prompt: str) -> bool:
    return re.search(rf"^{re.escape(lab)} ", prompt.split("ENEMY UNITS (visible)")[-1].split("\n\n")[0], re.M) is not None \
        if "ENEMY UNITS (visible)" in prompt else False


def score_lines(fmt: str, lines: list[str], view: BattleView, prompt: str) -> dict[str, Any]:
    ok, bad = [], []
    for l in lines:
        if l.lower() == "wait":
            ok.append(l)
            continue
        m = re.fullmatch(_UNITS + r"\s+attack\s+([a-z]{1,2})", l)
        good = bool(m and _units_ok(m[1], view) and _visible_enemy(m[2], prompt))
        if not m:
            m = re.fullmatch(_UNITS + r"\s+halt", l)
            good = bool(m and _units_ok(m[1], view))
        if not m and fmt == "dirs":
            m = re.fullmatch(_UNITS + r"\s+(move|run)\s+" + _DIR + r"\s+(\d{1,4})", l)
            good = bool(m and _units_ok(m[1], view) and 0 < int(m[4]) <= 1000)
            if not m:
                m = re.fullmatch(_UNITS + r"\s+form\s+" + _SHAPE + r"\s+" + _DIR, l)
                good = bool(m and _units_ok(m[1], view))
        if not m and fmt == "cells":
            m = re.fullmatch(_UNITS + r"\s+to\s+(\d{1,2})\s*,\s*(\d{1,2})(\s+run)?", l)
            good = bool(m and _units_ok(m[1], view) and view.cell_center(int(m[2]), int(m[3])))
            if not m:
                m = re.fullmatch(_UNITS + r"\s+form\s+" + _SHAPE + r"\s+(\d{1,2})\s*,\s*(\d{1,2})\s+" + _DIR, l)
                good = bool(m and _units_ok(m[1], view) and view.cell_center(int(m[3]), int(m[4])))
        if not m and fmt == "draw":
            m = re.fullmatch(r"run\s+" + _UNITS, l)
            good = bool(m and _units_ok(m[1], view))
        (ok if good else bad).append(l)
    return {"orders": len(ok), "bad_lines": bad}


_CELL = re.compile(r"\.|##|\[\]|[A-Za-z]{1,2}|\d")


def is_row(line: str) -> bool:
    """A map row: row number + at least 3 cell tokens, nothing else (not the column-number line)."""
    toks = line.split()
    return (len(toks) >= 4 and re.fullmatch(r"\d{1,2}", toks[0]) is not None
            and all(_CELL.fullmatch(t) for t in toks[1:]) and not all(re.fullmatch(r"\d{1,2}", t) for t in toks))


def read_grid(lines: list[str]) -> tuple[dict[str, list[tuple[int, int]]], list[int]]:
    """Cells of every label in a numbered map (column = token index after the row number). Tolerant of spacing."""
    where: dict[str, list[tuple[int, int]]] = {}
    widths = []
    for l in lines:
        if not is_row(l):
            continue
        toks = l.split()
        row = int(toks[0])
        widths.append(len(toks) - 1)
        for col, t in enumerate(toks[1:]):
            if re.fullmatch(r"[A-Za-z]{1,2}|\d", t):
                where.setdefault(t, []).append((col, row))
    return where, widths


def score_draw(reply: str, view: BattleView, prompt: str) -> dict[str, Any]:
    before, _ = read_grid(prompt.splitlines())
    lines = _clean(reply)
    after, widths = read_grid(lines)
    rows, cols = view.grid[3], view.grid[4]
    own = [k for k in before if k.isupper()]
    others = [k for k in before if not k.isupper()]
    extra = [l for l in lines if not is_row(l) and not re.fullmatch(r"(\d{1,2}\s*)+", l)
             and not l.startswith("MAP")]
    res = score_lines("draw", extra, view, prompt)
    res.update({
        "rows_ok": len(widths) == rows, "widths_ok": bool(widths) and all(w == cols for w in widths),
        "others_moved": sum(1 for k in others if after.get(k) != before[k]),
        "own_missing": [k for k in own if k not in after], "own_dupe": [k for k in own if len(after.get(k, [])) > 1],
        "own_moved": sum(1 for k in own if k in after and after[k] != before[k]),
        "unknown_labels": [k for k in after if k not in before],
    })
    res["orders"] += res["own_moved"]
    return res


from ai_agent.battle_ai.run_ascii import ask_model as call  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=7)
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--thinking", default="low")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--formats", default="dirs,cells,draw")
    a = ap.parse_args()
    from battle_bridge.unit_data import unit_classes
    from game_controler.start_game_continue.launch_continue import detect_game_root

    classes = unit_classes(detect_game_root(), None)
    jobs = []
    for name, (state, side, army) in scenarios().items():
        for fmt in a.formats.split(","):
            view = BattleView(side, army, classes, numbered=fmt != "dirs")
            prompt = view.prompt(state)
            jobs += [(name, fmt, view, prompt, rep) for rep in range(a.reps)]

    def run(job):
        name, fmt, view, prompt, rep = job
        r = call(SYSTEMS[fmt], prompt, a.model, a.thinking, a.timeout)
        rec = {"scenario": name, "format": fmt, "rep": rep, "prompt_chars": len(prompt) + len(SYSTEMS[fmt]), **r}
        if "reply" in r:
            rec.update(score_draw(r["reply"], view, prompt) if fmt == "draw"
                       else score_lines(fmt, _clean(r["reply"]), view, prompt))
        print(json.dumps({k: rec.get(k) for k in ("scenario", "format", "rep", "api_s", "out_tokens", "orders", "bad_lines")}),
              flush=True)
        return rec

    OUT.parent.mkdir(exist_ok=True)
    with ThreadPoolExecutor(a.workers) as pool:
        recs = list(pool.map(run, jobs))
    OUT.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    for fmt in a.formats.split(","):
        rs = [r for r in recs if r["format"] == fmt]
        good = [r for r in rs if "reply" in r]
        clean = [r for r in good if not r["bad_lines"] and r["orders"] > 0 and (fmt != "draw" or (
            r["rows_ok"] and r["widths_ok"] and not r["others_moved"] and not r["own_dupe"] and not r["unknown_labels"]))]
        med = lambda k: statistics.median([r[k] for r in good if r.get(k) is not None]) if good else None
        line = {"format": fmt, "calls": len(rs), "errors": len(rs) - len(good), "fully_valid": len(clean),
                "median_api_s": med("api_s"), "max_api_s": max((r["api_s"] for r in good), default=None),
                "median_wall_s": med("wall_s"), "median_out_tokens": med("out_tokens"), "median_prompt_chars": med("prompt_chars"),
                "bad_lines": sum(len(r["bad_lines"]) for r in good)}
        if fmt == "draw":
            line.update({"grid_shape_ok": sum(1 for r in good if r["rows_ok"] and r["widths_ok"]),
                         "replies_moving_enemies": sum(1 for r in good if r["others_moved"]),
                         "replies_missing_own": sum(1 for r in good if r["own_missing"])})
        print("SUMMARY " + json.dumps(line), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
