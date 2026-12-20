"""Order lines from the model -> battle_bridge commands (one command per unit, last order per unit wins).

Accepted lines (labels from battle_prompt.BattleView; "all" = every own unit):
  PLAN: <text>                             kept and shown in the next prompt
  A move NE 100 (run/walk accepted too)    8 compass directions, metres (group keeps its shape)
  A to 12,05 [run|walk]                    map cell column,row (group keeps its shape, centred on the cell)
Every move runs: the words run/walk are accepted but ignored.
  A,B attack c                             visible enemy only
  A,B face E                               turn where they stand
  A,B,C form <shape> [col,row] <dir>       units run to their places; each takes no new orders until it is in place
  wait
One order per unit per reply (the first counts). An order equal to the unit's current one
(same target, destination within SAME_M) is not sent again. Routing units take no orders.
Everything else is rejected with a reason. Model output is data: only these verbs, own labels,
visible enemy labels, cells on the drawn map and bounded distances reach the game.
"""
from __future__ import annotations

import math
import re
from typing import Any

from ai_agent.battle_ai.battle_prompt import DIRS, FORMATIONS, BattleView, role

COORD_LIMIT = 950.0
MAX_DIST = 1000
SPACING, DEPTH = 40.0, 45.0
SAME_M = 20.0  # a new destination this close to the current one is the same order
MISSILE = ("missile", "horse archers", "artillery")
_SEL = r"(all|[A-Z]{1,2}(?:\s*,\s*[A-Z]{1,2})*)"
_DIR = "(" + "|".join(sorted(DIRS, key=len, reverse=True)) + ")"
_CELL = r"(\d{1,2})\s*,\s*(\d{1,2})"
PATTERNS = [
    ("move", re.compile(_SEL + r"\s+(move|run|walk)\s+" + _DIR + r"\s+(\d{1,4})\s*m?", re.I)),
    ("to", re.compile(_SEL + r"\s+to\s+" + _CELL + r"(\s+run|\s+walk)?", re.I)),
    ("attack", re.compile(_SEL + r"\s+attack\s+([a-z]{1,2})")),
    ("face", re.compile(_SEL + r"\s+face\s+" + _DIR, re.I)),
    ("form", re.compile(_SEL + r"\s+form\s+(" + "|".join(FORMATIONS) + r")(?:\s+" + _CELL + r")?\s+" + _DIR, re.I)),
]


def dir_deg(d: str) -> float:
    return DIRS.index(d.upper()) * 45.0


def _clamp(v: float) -> float:
    return max(-COORD_LIMIT, min(COORD_LIMIT, v))


def _xz(u: dict[str, Any]) -> tuple[float, float]:
    return float(u["pos"]["x"]), float(u["pos"]["z"])


def shape_slots(units: list[dict[str, Any]], shape: str, x: float, z: float, deg: float,
                classes: dict[str, str]) -> list[tuple[dict[str, Any], float, float, float]]:
    """(unit, x, z, facing) per unit. Local frame: right = +lx, forward = +lz; rotated by deg (0 = north)."""
    n = len(units)
    a = math.radians(deg)

    def by_side(row: list[dict[str, Any]]) -> list[dict[str, Any]]:  # left to right as seen facing deg: no crossing
        return sorted(row, key=lambda u: _xz(u)[0] * math.cos(a) - _xz(u)[1] * math.sin(a))

    local: list[tuple[dict[str, Any], float, float, float]] = []  # unit, lx, lz, facing offset
    if shape in ("line", "column"):
        units = by_side(units) if shape == "line" else sorted(
            units, key=lambda u: -(_xz(u)[0] * math.sin(a) + _xz(u)[1] * math.cos(a)))  # column: front unit first
        for i, u in enumerate(units):
            local.append((u, (i - (n - 1) / 2) * SPACING, 0.0, 0.0) if shape == "line" else (u, 0.0, -i * DEPTH, 0.0))
    elif shape == "square":
        side = max(1, math.ceil(n / 4))
        half = side * SPACING / 2
        for i, u in enumerate(units):
            s, k = i % 4, i // 4  # sides front, right, back, left; k-th unit along that side
            along = (k - (math.ceil((n - s) / 4) - 1) / 2) * SPACING
            lx, lz = [(along, half), (half, -along), (-along, -half), (-half, along)][s]
            local.append((u, lx, lz, s * 90.0))
    else:  # archers_front / archers_back: two ranks; cavalry on the wings of the melee rank
        missile = [u for u in units if role(u, classes) in MISSILE]
        cav = [u for u in units if u not in missile and role(u, classes) == "cavalry"]
        melee = [u for u in units if u not in missile and u not in cav]
        missile, melee, cav = by_side(missile), by_side(melee), by_side(cav)
        melee = cav[: len(cav) // 2] + melee + cav[len(cav) // 2:]
        front, back = (missile, melee) if shape == "archers_front" else (melee, missile)
        if not front:
            front, back = back, []
        for rank, (row, lz) in enumerate(((front, 0.0), (back, -DEPTH))):
            for i, u in enumerate(row):
                local.append((u, (i - (len(row) - 1) / 2) * SPACING, lz, 0.0))
    out = []
    for u, lx, lz, off in local:
        wx = x + lx * math.cos(a) + lz * math.sin(a)
        wz = z - lx * math.sin(a) + lz * math.cos(a)
        out.append((u, _clamp(wx), _clamp(wz), (deg + off) % 360))
    return out


def same_order(cmd: tuple[str, ...], cur: dict[str, Any] | None, target_key: str | None = None) -> bool:
    """True when cmd repeats the unit's current order (nothing would change in the game)."""
    if not cur:
        return False
    if cmd[0] == "halt":
        return cur["verb"] == "halt"
    if cmd[0] == "attack":
        return cur["verb"] == "attack" and target_key == cur["target"]
    if cmd[0] in ("move", "place") and cur["verb"] == "move":
        return (math.hypot(float(cmd[2]) - cur["x"], float(cmd[3]) - cur["z"]) < SAME_M
                and (cmd[-1] == "1") == bool(cur.get("run"))
                and (cmd[0] == "move" or abs((float(cmd[4]) - cur.get("face", -999) + 180) % 360 - 180) < 30))
    return False


def parse(reply: str, view: BattleView, state: dict[str, Any]) -> dict[str, Any]:
    """Return {"cmds": {unit id: command}, "ok": lines, "bad": 'line (reason)', "unchanged": n, "plan": str|None}."""
    by_id: dict[str, dict[str, Any]] = {}
    for a in state.get("alliances", []):
        for r in a.get("armies", []):
            for u in r.get("units", []):
                by_id[u["id"]] = u
    own = {lab: by_id[i] for lab, i in view.ids.items() if lab.isupper() and i in by_id}
    visible = set(view.visible)
    cmds: dict[str, tuple[str, ...]] = {}
    ordered: set[str] = set()  # units that already got an order in this reply
    ok, bad = [], []
    unchanged, plan = 0, None
    forms: list[list[str]] = []
    for raw in reply.replace("```", "").splitlines():
        line = raw.strip().rstrip(".")
        if line.upper().startswith("PLAN:"):
            plan = plan or line[5:].strip()[:200] or None
            continue
        if not line or line.lower() in ("wait", "orders:", "your orders:"):
            continue
        kind = m = None
        for kind, pat in PATTERNS:
            m = pat.fullmatch(line)
            if m:
                break
        if not m:
            bad.append(f"'{line}' (not an order)")
            continue
        every = m[1].lower() == "all"  # "all" skips routing units without a note
        labels = [lab for lab, u in own.items() if not (u.get("routing") or u.get("shattered"))] if every \
            else [s.strip() for s in m[1].split(",")]
        missing = [lab for lab in labels if lab not in own]
        if missing:
            bad.append(f"'{line}' (no unit of yours called {missing[0]})")
            continue
        busy = view.forming()
        if every:
            labels = [lab for lab in labels if view.key(own[lab]) not in busy]
        forming = [lab for lab in labels if view.key(own[lab]) in busy]
        labels = [lab for lab in labels if lab not in forming]
        routing = [lab for lab in labels if own[lab].get("routing") or own[lab].get("shattered")]
        twice = [lab for lab in labels if own[lab]["id"] in ordered]
        labels = [lab for lab in labels if lab not in routing and lab not in twice]
        notes = ([f"{','.join(forming)} still forming, wait until in place"] if forming else []) + \
                ([f"{','.join(routing)} routing, cannot take orders"] if routing else []) + \
                ([f"{','.join(twice)} already ordered, kept the first" if len(twice) > 1 else f"{twice[0]} already ordered, kept the first"] if twice else [])
        if not labels:
            bad.append(f"'{line}' ({'; '.join(notes) or 'all units still forming or routing'})")
            continue
        if notes:
            bad.append(f"'{line}' ({'; '.join(notes)}; the rest done)")
        units = [own[lab] for lab in labels]
        cx = sum(_xz(u)[0] for u in units) / len(units)
        cz = sum(_xz(u)[1] for u in units) / len(units)
        new: dict[str, tuple[str, ...]] = {}
        if kind == "move":
            dist = int(m[4])
            if not 0 < dist <= MAX_DIST:
                bad.append(f"'{line}' (distance must be 1..{MAX_DIST})")
                continue
            a = math.radians(dir_deg(m[3]))
            dx, dz = dist * math.sin(a), dist * math.cos(a)
            for u in units:
                x, z = _xz(u)
                new[u["id"]] = ("move", u["id"], f"{_clamp(x + dx):.0f}", f"{_clamp(z + dz):.0f}",
                                "1")  # every move runs
        elif kind == "to":
            target = view.cell_center(int(m[2]), int(m[3]))
            if target is None:
                bad.append(f"'{line}' (cell {m[2]},{m[3]} is not on the map)")
                continue
            for u in units:
                x, z = _xz(u)
                new[u["id"]] = ("move", u["id"], f"{_clamp(target[0] + x - cx):.0f}", f"{_clamp(target[1] + z - cz):.0f}",
                                "1")
        elif kind == "face":  # turn where it stands (place at its own position)
            for u in units:
                x, z = _xz(u)
                new[u["id"]] = ("place", u["id"], f"{x:.0f}", f"{z:.0f}", f"{dir_deg(m[2]):.0f}", ".", "1")
        elif kind == "attack":
            if m[2] not in visible:
                bad.append(f"'{line}' ({m[2]} is not a visible enemy)")
                continue
            for u in units:
                new[u["id"]] = ("attack", u["id"], view.ids[m[2]], "1")
        else:  # form
            shape, deg = m[2].lower(), dir_deg(m[5])
            at = (cx, cz)
            if m[3] is not None:
                at = view.cell_center(int(m[3]), int(m[4]))
                if at is None:
                    bad.append(f"'{line}' (cell {m[3]},{m[4]} is not on the map)")
                    continue
            for u, x, z, face in shape_slots(units, shape, at[0], at[1], deg, view.classes):
                new[u["id"]] = ("place", u["id"], f"{x:.0f}", f"{z:.0f}", f"{face:.0f}", ".", "1")  # run into place
            forms.append([u["id"] for u in units])
        ordered.update(new)
        for uid, cmd in new.items():
            target = view.key(by_id[cmd[2]]) if cmd[0] == "attack" and cmd[2] in by_id else None
            if same_order(cmd, view.orders.get(view.key(by_id[uid])), target):
                unchanged += 1
            else:
                cmds[uid] = cmd
        if line not in ok:
            ok.append(line)
    return {"cmds": cmds, "ok": ok, "bad": bad, "unchanged": unchanged, "plan": plan, "forms": forms}
