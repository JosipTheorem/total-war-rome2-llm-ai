"""ROME II turn runner: state -> briefing -> real CLI model -> validated orders -> execute -> end turn.

Model output is data only (a JSON object of orders). Every order is validated against the current
state and executed through the verified bridge commands (bridge/lua/live/commands.lua) or UI actions
(bridge/ui_actions.py). Results are checked by readback and logged per turn.

  python ai_agent/rome2_turn.py --turns 5 [--model sonnet] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from ai_agent.claude_agent.client import send_message  # noqa: E402
from bridge import ui_actions  # noqa: E402
from bridge.client import request  # noqa: E402

RUNS_DIR = REPO_ROOT / "research" / "rome2" / "runs"
NEARBY_RADIUS = 45.0
KEY_RE = re.compile(r"^[A-Za-z0-9_]+$")
STANCES = {"default", "ambush", "forced_march", "double_time", "raid", "muster", "set_camp", "patrol"}

SYSTEM_RULES = """You command the player's faction in Total War: ROME II for one campaign turn.
Reply with ONLY one JSON object, no prose outside it:
{"reasoning": "<2-4 short sentences>", "orders": [ ... ]}
Allowed orders (use only cqi/region/unit/tech keys that appear in the briefing):
  {"type": "move_to_region", "cqi": <own army cqi>, "region": "<region key>"}   march toward that region's settlement (stops adjacent if foreign)
  {"type": "join_garrison", "cqi": <own army cqi>, "region": "<own or allied region key>"}
  {"type": "attack", "cqi": <own army cqi>, "target_cqi": <enemy general cqi from nearby_foreign_forces>}
  {"type": "attack_settlement", "cqi": <own army cqi>, "region": "<enemy region key>"}
  {"type": "stance", "cqi": <own army cqi>, "stance": "default|ambush|forced_march|raid|muster|set_camp"}
  {"type": "recruit", "cqi": <own army cqi>, "unit_key": "<key from that army's recruit_options>"}  (max 3 recruits per turn)
  {"type": "research", "tech_key": "<key from research_options with state active>"}
  {"type": "tax", "band": 0-4}   (0=70% very low ... 2=110% normal ... 4=150% very high)
  {"type": "event_choice", "option": "<option id from pending_event.choices>"}  (answer the open decision first)
Keep treasury above 500 after recruiting. Armies outside own territory cannot recruit.
Orders execute in the given order. An empty orders list is allowed."""


def player_of(state: dict[str, Any]) -> dict[str, Any]:
    return next(f for f in state["factions"] if f.get("is_human"))


def get_state() -> dict[str, Any]:
    data = request("state", timeout_s=90)
    if not data.get("ok"):
        raise RuntimeError(f"state failed: {data}")
    return data


def build_briefing(state: dict[str, Any]) -> dict[str, Any]:
    me = player_of(state)
    regions = {r["name"]: r for r in state["regions"]}
    my_regions = set(me["regions"])
    by_faction = {f["name"]: f for f in state["factions"]}

    armies = []
    for force in me["forces"]:
        if not force.get("is_army") or force.get("x") is None:
            continue
        units: dict[str, int] = {}
        for u in force["units"]:
            units[u["unit_key"]] = units.get(u["unit_key"], 0) + 1
        armies.append({
            "cqi": force["general_cqi"], "x": force["x"], "y": force["y"], "region": force.get("region"),
            "in_own_territory": force.get("region") in my_regions,
            "in_settlement": force.get("has_garrison_residence"), "unit_count": len(force["units"]),
            "units": units, "upkeep": force.get("upkeep"),
        })

    def near_any_army(x: float, y: float) -> float:
        return min((math.hypot(x - a["x"], y - a["y"]) for a in armies), default=1e9)

    nearby_forces = []
    for fac in state["factions"]:
        if fac["name"] == me["name"]:
            continue
        for force in fac["forces"]:
            if force.get("x") is None or not force.get("is_army"):
                continue
            dist = near_any_army(force["x"], force["y"])
            if dist <= NEARBY_RADIUS:
                nearby_forces.append({
                    "faction": fac["name"], "general_cqi": force["general_cqi"], "x": force["x"], "y": force["y"],
                    "region": force.get("region"), "unit_count": len(force["units"]), "distance": round(dist, 1),
                    "at_war_with_us": fac["name"] in me["at_war_with"],
                })
    nearby_forces.sort(key=lambda f: f["distance"])

    frontier: set[str] = set()
    for key in my_regions:
        frontier.update(regions.get(key, {}).get("adjacent_regions", []))
    frontier -= my_regions
    neighbour_regions = []
    for key in sorted(frontier):
        r = regions.get(key, {})
        owner = r.get("owner")
        neighbour_regions.append({
            "region": key, "owner": owner, "x": r.get("settlement_x"), "y": r.get("settlement_y"),
            "owner_at_war_with_us": owner in me["at_war_with"],
            "owner_attitude_to_us": (by_faction.get(owner) or {}).get("attitudes", {}).get(me["name"]),
            "owner_region_count": len((by_faction.get(owner) or {}).get("regions", [])),
        })

    own_regions = []
    for key in sorted(my_regions):
        r = regions.get(key, {})
        own_regions.append({
            "region": key, "public_order": r.get("public_order"), "wealth": r.get("region_wealth"),
            "buildings": [s.get("building") for s in r.get("slots", []) if s.get("building")],
            "empty_slots": sum(1 for s in r.get("slots", []) if not s.get("has_building")),
        })

    return {
        "turn": state["turn"], "faction": me["name"], "culture": me.get("subculture"),
        "treasury": me["treasury"], "tax_level": me.get("tax_level"), "tax_band": me.get("tax_category"),
        "at_war_with": me["at_war_with"], "allied_with": me["allied_with"], "trading_with": me["trading_with"],
        "attitudes": me.get("attitudes", {}), "research_queue_idle": me.get("research_queue_idle"),
        "own_regions": own_regions, "armies": armies, "nearby_foreign_forces": nearby_forces[:15],
        "neighbour_regions": neighbour_regions,
    }


def enrich_options(briefing: dict[str, Any], log: list[str]) -> None:
    """Add pending event, recruit and research options read from the live UI (only where they exist)."""
    accepted = ui_actions.dismiss_info_events()
    if accepted:
        briefing["events_this_turn"] = accepted
    event = ui_actions.read_event()
    if event and event["choices"]:
        briefing["pending_event"] = event
    for army in briefing["armies"]:
        if not army["in_own_territory"]:
            continue
        try:
            army["recruit_options"] = [
                {k: o[k] for k in ("unit_key", "cost", "turns") if k in o}
                for o in ui_actions.recruit_options(army["cqi"]) if o.get("state") == "active"
            ]
        except ui_actions.UIActionError as exc:
            log.append(f"recruit_options {army['cqi']}: {exc}")
    if briefing.get("research_queue_idle"):
        options = []
        for category in ("military", "civil"):
            try:
                options += [o for o in ui_actions.research_options(category) if o["state"] == "active"]
            except ui_actions.UIActionError as exc:
                log.append(f"research_options {category}: {exc}")
        briefing["research_options"] = options


def parse_orders(text: str) -> dict[str, Any]:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in model reply")
    data = json.loads(text[start:end + 1])
    if not isinstance(data, dict) or not isinstance(data.get("orders", []), list):
        raise ValueError("reply must be an object with an orders list")
    return data


def cmd(name: str, **kwargs: Any) -> dict[str, Any]:
    args = ";".join([f"name={name}"] + [f"{k}={v}" for k, v in kwargs.items()])
    return request("cmd", args, timeout_s=30)


def execute(order: dict[str, Any], briefing: dict[str, Any], recruits_done: list[int]) -> dict[str, Any]:
    kind = order.get("type")
    own_cqis = {a["cqi"] for a in briefing["armies"]}
    regions = {r["region"] for r in briefing["neighbour_regions"]} | {r["region"] for r in briefing["own_regions"]}

    def need_own(key: str = "cqi") -> int:
        cqi = order.get(key)
        if not isinstance(cqi, int) or cqi not in own_cqis:
            raise ValueError(f"{key}={cqi!r} is not one of our armies")
        return cqi

    def need_region() -> str:
        region = order.get("region")
        if not isinstance(region, str) or region not in regions:
            raise ValueError(f"region {region!r} not in briefing")
        return region

    if kind == "move_to_region":
        cqi, region = need_own(), need_region()
        if region in {r["region"] for r in briefing["own_regions"]}:
            return cmd("join_garrison", cqi=cqi, region=region)
        target = next(r for r in briefing["neighbour_regions"] if r["region"] == region)
        army = next(a for a in briefing["armies"] if a["cqi"] == cqi)
        # Verified 2026-12-20: move_to onto a foreign settlement tile is silently rejected; a point a few
        # tiles short on our side is accepted.
        dx, dy = army["x"] - target["x"], army["y"] - target["y"]
        dist = math.hypot(dx, dy) or 1.0
        step = min(4.0, dist)
        tx, ty = round(target["x"] + dx / dist * step), round(target["y"] + dy / dist * step)
        return cmd("move", cqi=cqi, x=tx, y=ty)
    if kind == "join_garrison":
        return cmd("join_garrison", cqi=need_own(), region=need_region())
    if kind == "attack":
        targets = {f["general_cqi"] for f in briefing["nearby_foreign_forces"] if f["at_war_with_us"]}
        target = order.get("target_cqi")
        if target not in targets:
            raise ValueError(f"target_cqi {target!r} is not a nearby enemy")
        cqi = need_own()
        before = position_of(cqi)
        res = cmd("attack", cqi=cqi, target_cqi=target)
        time.sleep(2.0)
        if position_of(cqi) == before and not ui_actions.read_pre_battle():
            # Verified 2026-12-20: attack() on a target out of reach this turn is ignored. March toward it.
            enemy = next(f for f in briefing["nearby_foreign_forces"] if f["general_cqi"] == target)
            dx, dy = before[0] - enemy["x"], before[1] - enemy["y"]
            dist = math.hypot(dx, dy) or 1.0
            tx, ty = round(enemy["x"] + dx / dist * 2), round(enemy["y"] + dy / dist * 2)
            res = {**cmd("move", cqi=cqi, x=tx, y=ty), "fallback": "attack out of reach; marching toward target"}
        return res
    if kind == "attack_settlement":
        region = need_region()
        owner = next((r["owner"] for r in briefing["neighbour_regions"] if r["region"] == region), None)
        if owner not in briefing["at_war_with"]:
            raise ValueError(f"{region} owner {owner} is not at war with us")
        return cmd("attack_settlement", cqi=need_own(), region=region)
    if kind == "stance":
        stance = order.get("stance")
        if stance not in STANCES:
            raise ValueError(f"bad stance {stance!r}")
        return cmd("stance", cqi=need_own(), stance=stance)
    if kind == "recruit":
        if len(recruits_done) >= 3:
            raise ValueError("recruit limit reached")
        cqi, unit_key = need_own(), order.get("unit_key")
        if not isinstance(unit_key, str) or not KEY_RE.match(unit_key):
            raise ValueError("bad unit_key")
        result = ui_actions.recruit(cqi, unit_key)
        if result.get("ok"):
            recruits_done.append(cqi)
        return result
    if kind == "research":
        tech = order.get("tech_key")
        options = {o["tech_key"] for o in briefing.get("research_options", [])}
        if tech not in options:
            raise ValueError(f"tech {tech!r} not in research_options")
        for category in ("military", "civil"):
            try:
                return ui_actions.research(tech, category)
            except ui_actions.UIActionError:
                continue
        raise ValueError(f"could not start research {tech}")
    if kind == "event_choice":
        return ui_actions.choose_event(str(order.get("option")))
    if kind == "tax":
        band = order.get("band")
        if band not in (0, 1, 2, 3, 4):
            raise ValueError("band must be 0..4")
        return cmd("set_tax_rate", band=band)
    raise ValueError(f"unknown order type {kind!r}")


def answer_offer(offer: dict[str, Any], faction: str, treasury: int, model: str | None) -> bool:
    """Ask the model to accept or decline an AI proposal. Output is data: {"accept": true|false}."""
    prompt = (
        f"You lead {faction} in Total War: ROME II (treasury {treasury}). Another faction proposes a deal.\n"
        f"OFFER: {json.dumps(offer)}\n"
        'Reply with ONLY {"accept": true} or {"accept": false}, plus an optional "reason" field.'
    )
    reply = send_message(prompt, model=model, timeout=300)
    data = parse_orders_like(reply if isinstance(reply, str) else json.dumps(reply))
    return data.get("accept") is True


def handle_battle(model: str | None, faction: str, log: list[dict[str, Any]] | None) -> bool:
    """If a pre-battle popup is open, let the model choose autoresolve(+stance) or retreat, then
    read and dismiss the results. Returns True when something was handled."""
    info = ui_actions.read_pre_battle()
    handled = False
    if info:
        prompt = (
            f"You lead {faction} in Total War: ROME II. A battle is about to start.\n"
            f"BATTLE: {json.dumps(info)}\n"
            "deployed/reinforcing lists are [ours, enemy] soldier counts. Manual battle is not available.\n"
            'Reply with ONLY {"choice": "autoresolve", "stance": "aggressive|balanced|defensive"} '
            'or {"choice": "retreat"} (retreat only if it is in the buttons list).'
        )
        reply = send_message(prompt, model=model, timeout=300)
        data = parse_orders_like(reply if isinstance(reply, str) else json.dumps(reply))
        choice = data.get("choice") if data.get("choice") in ("autoresolve", "retreat") else "autoresolve"
        if choice == "retreat" and "button_retreat" not in info["buttons"]:
            choice = "autoresolve"
        stance = data.get("stance") if data.get("stance") in ("aggressive", "balanced", "defensive") else "balanced"
        outcome = ui_actions.resolve_pre_battle(choice, stance)
        outcome.pop("visible_after", None)
        time.sleep(3.0)
        outcome["result"] = ui_actions.dismiss_battle_results()
        if log is not None:
            log.append({"battle": outcome})
        handled = True
    result = ui_actions.dismiss_battle_results()
    if result and log is not None:
        log.append({"battle_result": result})
    return handled or bool(result)


def parse_orders_like(text: str) -> dict[str, Any]:
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1]) if 0 <= start < end else {}


MOVING_ORDERS = {"move_to_region", "join_garrison", "attack", "attack_settlement"}


def position_of(cqi: Any) -> tuple[Any, Any] | None:
    if not isinstance(cqi, int):
        return None
    for fac in get_state()["factions"]:
        for c in fac["characters"]:
            if c.get("cqi") == cqi:
                return (c.get("logical_position_x"), c.get("logical_position_y"))
    return None


def wait_position_change(cqi: int, before: tuple[Any, Any], timeout_s: float = 8.0) -> tuple[Any, Any] | None:
    deadline = time.monotonic() + timeout_s
    pos = before
    while time.monotonic() < deadline:
        time.sleep(1.5)
        pos = position_of(cqi)
        if pos != before:
            time.sleep(1.5)  # let the march finish before the next order
            return position_of(cqi)
    return pos


def end_turn_and_wait(turn: int, timeout_s: float = 900.0, model: str | None = None,
                      faction: str = "", treasury: int = 0, log: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    res = cmd("end_turn")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        time.sleep(3.0)
        try:
            if handle_battle(model, faction, log):
                continue
            offer = ui_actions.read_diplomacy_offer()
            if offer:
                accept = answer_offer(offer, faction, treasury, model)
                outcome = ui_actions.respond_diplomacy_offer(accept)
                if log is not None:
                    log.append(outcome)
                continue
            ui_actions.dismiss_diplomacy_reply()
            ui_actions.dismiss_info_events()
        except (TimeoutError, ui_actions.UIActionError, ValueError) as exc:
            if log is not None:
                log.append({"error": str(exc)})
        try:
            s = get_state()
        except (TimeoutError, RuntimeError):
            continue  # bridge busy during AI turns
        if (s.get("turn") or 0) > turn and s.get("is_player_turn"):
            return {"ended": True, "response": res, "turn": s["turn"]}
    return {"ended": False, "response": res}


def play_turn(run_dir: Path, model: str | None, dry_run: bool) -> dict[str, Any]:
    state = get_state()
    log: list[str] = []
    briefing = build_briefing(state)
    enrich_options(briefing, log)
    prompt = SYSTEM_RULES + "\n\nBRIEFING:\n" + json.dumps(briefing, separators=(",", ":"))
    record: dict[str, Any] = {"turn": state["turn"], "briefing": briefing, "notes": log}
    if dry_run:
        record["prompt_chars"] = len(prompt)
        return record
    started = time.monotonic()
    reply = send_message(prompt, model=model, timeout=600)
    record["model_seconds"] = round(time.monotonic() - started, 1)
    record["reply"] = reply
    plan = parse_orders(reply if isinstance(reply, str) else json.dumps(reply))
    record["reasoning"] = plan.get("reasoning")
    results = []
    recruits_done: list[int] = []
    for order in plan.get("orders", [])[:20]:
        try:
            before = position_of(order.get("cqi")) if order.get("type") in MOVING_ORDERS else None
            outcome = execute(order, briefing, recruits_done)
            ok = bool(outcome.get("ok", True))
            if before is not None:
                after = wait_position_change(order.get("cqi"), before)
                outcome = {**outcome, "position_before": before, "position_after": after}
                if after == before:
                    ok = False
                    outcome["error"] = "no movement observed (unreachable target, no action points, or blocked)"
            results.append({"order": order, "ok": ok, "result": outcome, "error": outcome.get("error")})
        except (ValueError, ui_actions.UIActionError, TimeoutError) as exc:
            results.append({"order": order, "ok": False, "error": str(exc)})
        time.sleep(0.5)
        battle_log: list[dict[str, Any]] = []
        if handle_battle(model, briefing["faction"], battle_log):
            results[-1]["battle"] = battle_log
        closed = ui_actions.close_blocking_panels()
        if closed:
            results[-1]["closed_panels"] = closed
    record["results"] = results
    after = player_of(get_state())
    record["after"] = {"treasury": after["treasury"], "tax_level": after.get("tax_level"),
                       "research_queue_idle": after.get("research_queue_idle"),
                       "armies": [(f["general_cqi"], f.get("x"), f.get("y"), len(f["units"])) for f in after["forces"]]}
    record["closed_before_end_turn"] = ui_actions.close_blocking_panels()
    record["events_accepted_before_end_turn"] = ui_actions.dismiss_info_events()
    leftover = ui_actions.read_event()
    if leftover and leftover["choices"]:
        default = "decline_button" if any(c["option"] == "decline_button" for c in leftover["choices"]) \
            else leftover["choices"][-1]["option"]
        record["event_default_choice"] = {"event": leftover["titles"], "chosen": default}
        ui_actions.choose_event(default)
        ui_actions.dismiss_info_events()
    out = run_dir / f"turn_{state['turn']:03d}.json"
    out.write_text(json.dumps(record, indent=1), encoding="utf-8")  # keep the log even if end turn hangs
    record["ai_turn_diplomacy"] = []
    record["end_turn"] = end_turn_and_wait(state["turn"], model=model, faction=briefing["faction"],
                                           treasury=record["after"]["treasury"], log=record["ai_turn_diplomacy"])
    out.write_text(json.dumps(record, indent=1), encoding="utf-8")
    return record


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--turns", type=int, default=1)
    ap.add_argument("--model", default=None)
    ap.add_argument("--dry-run", action="store_true", help="build the briefing only, no model call or orders")
    args = ap.parse_args(argv)
    run_dir = RUNS_DIR / time.strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    for _ in range(args.turns):
        record = play_turn(run_dir, args.model, args.dry_run)
        summary = {
            "turn": record["turn"], "reasoning": record.get("reasoning"),
            "orders": [(r["order"].get("type"), r["ok"], r.get("error")) for r in record.get("results", [])],
            "end_turn": (record.get("end_turn") or {}).get("ended"), "model_seconds": record.get("model_seconds"),
            "prompt_chars": record.get("prompt_chars"),
        }
        print(json.dumps(summary, indent=1), flush=True)
        if args.dry_run:
            print(json.dumps(record["briefing"], indent=1)[:6000])
            break
        if not (record.get("end_turn") or {}).get("ended"):
            print("turn did not end cleanly; stopping", flush=True)
            return 1
    print(f"logs: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
