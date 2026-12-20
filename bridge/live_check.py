"""Live command checks against the running game: run a command, then verify by state readback.

Usage:
  python bridge/live_check.py <check> [...]      e.g. move tax war_peace trade stance garrison end_turn
Results are appended to research/rome2/dumps/live_checks.jsonl (gitignored) and printed.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from bridge.client import request  # noqa: E402

LOG = REPO_ROOT / "research" / "rome2" / "dumps" / "live_checks.jsonl"


def state() -> dict[str, Any]:
    data = request("state", timeout_s=60)
    if not data.get("ok"):
        raise RuntimeError(data)
    return data


def player(s: dict[str, Any]) -> dict[str, Any]:
    return next(f for f in s["factions"] if f.get("is_human"))


def character(s: dict[str, Any], cqi: int) -> dict[str, Any] | None:
    for f in s["factions"]:
        for c in f["characters"]:
            if c.get("cqi") == cqi:
                return c
    return None


def cmd(name: str, **kwargs: Any) -> dict[str, Any]:
    args = ";".join([f"name={name}"] + [f"{k}={v}" for k, v in kwargs.items()])
    return request("cmd", args, timeout_s=30)


def wait_for(predicate: Callable[[dict[str, Any]], bool], timeout_s: float = 20.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    s = state()
    while not predicate(s) and time.monotonic() < deadline:
        time.sleep(1.0)
        s = state()
    return s


def record(check: str, status: str, detail: dict[str, Any]) -> None:
    entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "check": check, "status": status, **detail}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    print(json.dumps(entry, indent=1))


def pick_field_army(s: dict[str, Any]) -> dict[str, Any]:
    """An own general with an army, not in a settlement, with movement left (0% = full AP in Rome II)."""
    p = player(s)
    for c in p["characters"]:
        if c.get("character_type") == "general" and c.get("has_military_force") and not c.get("in_settlement"):
            return c
    raise RuntimeError("no field army available")


def check_move() -> None:
    s = state()
    c = pick_field_army(s)
    x0, y0 = c["logical_position_x"], c["logical_position_y"]
    tx, ty = x0 - 2, y0 - 2
    res = cmd("move", cqi=c["cqi"], x=tx, y=ty)
    s2 = wait_for(lambda st: (character(st, c["cqi"]) or {}).get("logical_position_x") != x0)
    c2 = character(s2, c["cqi"]) or {}
    moved = (c2.get("logical_position_x"), c2.get("logical_position_y")) != (x0, y0)
    record("move", "pass" if moved else "fail", {
        "cqi": c["cqi"], "from": [x0, y0], "target": [tx, ty],
        "to": [c2.get("logical_position_x"), c2.get("logical_position_y")],
        "ap_before": c.get("action_points_remaining_percent"), "ap_after": c2.get("action_points_remaining_percent"),
        "response": res,
    })


def check_tax() -> None:
    before = player(state()).get("tax_level")
    target = 130 if before != 130 else 90
    res = cmd("set_tax_rate", level=target)
    after = player(wait_for(lambda st: player(st).get("tax_level") != before, 10)).get("tax_level")
    cmd("set_tax_rate", level=before)
    restored = player(wait_for(lambda st: player(st).get("tax_level") == before, 10)).get("tax_level")
    record("set_tax_rate", "pass" if after == target and restored == before else "fail",
           {"before": before, "target": target, "after": after, "restored": restored, "response": res})


def check_war_peace(target: str = "rom_volcae") -> None:
    before = player(state())["treaties"].get(target)
    res_war = cmd("declare_war", target=target)
    s = wait_for(lambda st: target in player(st)["at_war_with"], 10)
    at_war = target in player(s)["at_war_with"]
    record("declare_war", "pass" if at_war else "fail",
           {"target": target, "before": before, "after": player(s)["treaties"].get(target), "response": res_war})
    res_peace = cmd("make_peace", target=target)
    s = wait_for(lambda st: target not in player(st)["at_war_with"], 10)
    peace = target not in player(s)["at_war_with"]
    record("make_peace", "pass" if peace else "fail",
           {"target": target, "after": player(s)["treaties"].get(target), "response": res_peace})


def check_trade(target: str = "rom_carnutes") -> None:
    before = player(state())["treaties"].get(target)
    res = cmd("make_trade_agreement", target=target)
    s = wait_for(lambda st: target in player(st)["trading_with"], 10)
    record("make_trade_agreement", "pass" if target in player(s)["trading_with"] else "fail",
           {"target": target, "before": before, "after": player(s)["treaties"].get(target), "response": res})


def check_stance() -> None:
    c = pick_field_army(state())
    res = cmd("stance", cqi=c["cqi"], stance="ambush")
    s = wait_for(lambda st: (character(st, c["cqi"]) or {}).get("is_ambushing") is True, 10)
    after = (character(s, c["cqi"]) or {}).get("is_ambushing")
    record("stance_ambush", "pass" if after else "fail", {"cqi": c["cqi"], "is_ambushing": after, "response": res})
    res2 = cmd("stance", cqi=c["cqi"], stance="default")
    s = wait_for(lambda st: (character(st, c["cqi"]) or {}).get("is_ambushing") is False, 10)
    after2 = (character(s, c["cqi"]) or {}).get("is_ambushing")
    record("stance_default", "pass" if after2 is False else "fail",
           {"cqi": c["cqi"], "is_ambushing": after2, "response": res2})


def check_garrison() -> None:
    s = state()
    c = pick_field_army(s)
    region = player(s)["home_region"]
    res = cmd("join_garrison", cqi=c["cqi"], region=region)
    s2 = wait_for(lambda st: (character(st, c["cqi"]) or {}).get("in_settlement") is True, 20)
    c2 = character(s2, c["cqi"]) or {}
    record("join_garrison", "pass" if c2.get("in_settlement") else "fail", {
        "cqi": c["cqi"], "region": region, "in_settlement": c2.get("in_settlement"),
        "pos": [c2.get("logical_position_x"), c2.get("logical_position_y")], "response": res,
    })


def check_end_turn() -> None:
    s = state()
    turn = s["turn"]
    since = max((e["seq"] for e in s["recent_events"]), default=0)
    res = cmd("end_turn")
    s2 = wait_for(lambda st: st.get("turn") != turn and st.get("is_player_turn") is True, 300)
    events = request("events", f"since={since}")["events"]
    names = [e["name"] for e in events]
    record("end_turn", "pass" if s2.get("turn") == turn + 1 else "fail", {
        "turn_before": turn, "turn_after": s2.get("turn"), "is_player_turn": s2.get("is_player_turn"),
        "events": {n: names.count(n) for n in sorted(set(names))}, "response": res,
    })


CHECKS = {
    "move": check_move, "tax": check_tax, "war_peace": check_war_peace, "trade": check_trade,
    "stance": check_stance, "garrison": check_garrison, "end_turn": check_end_turn,
}

if __name__ == "__main__":
    for name in sys.argv[1:]:
        try:
            CHECKS[name]()
        except Exception as exc:  # record and continue with the next check
            record(name, "error", {"error": repr(exc)})
