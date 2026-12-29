"""UI-driven campaign actions for things Rome II's Lua API cannot do (recruitment, construction, ...).

Each action is a short sequence of SimulateClick calls on named UI components (the game's own UI
code runs; no mouse, no screenshots), with a readback check after every step and a final
verification against the model (treasury, unit counts). Inputs are validated keys, never code.

  python bridge/ui_actions.py recruit <army_cqi> <unit_key>
  python bridge/ui_actions.py recruit_options <army_cqi>
  python bridge/ui_actions.py research_options [category]
  python bridge/ui_actions.py research <tech_key> [category]
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge.client import request  # noqa: E402

KEY_RE = re.compile(r"^[A-Za-z0-9_]+$")
STEP_DELAY_S = 0.8  # bridge polls every 0.5 s; give the UI one more frame


class UIActionError(RuntimeError):
    pass


def _kids(node: dict[str, Any]) -> list[dict[str, Any]]:
    kids = node.get("kids", [])
    if isinstance(kids, dict):
        kids = [kids[k] for k in sorted(kids, key=int)]
    return kids


def dump(path: str, depth: int = 0, max_children: int = 60) -> dict[str, Any] | None:
    data = request("ui_dump", f"path={path};depth={depth};max={max_children}")
    if not data.get("ok"):
        return None
    return data["tree"]


def click(path: str) -> None:
    data = request("ui_click", f"path={path}")
    if not data.get("ok"):
        raise UIActionError(f"click {path} failed: {data.get('error')}")
    time.sleep(STEP_DELAY_S)


def treasury() -> int:
    data = request("state", timeout_s=60)
    return next(f for f in data["factions"] if f.get("is_human"))["treasury"]


def select_army(cqi: int) -> None:
    row = f"character_row_{cqi}"
    if dump(row) is None:
        click("tab_units")
    node = dump(row)
    if node is None:
        raise UIActionError(f"army {cqi} not in the forces list (not ours, or not an army)")
    if node.get("state") != "selected":
        click(row)
    group = dump("button_group_army")
    if not group or not group.get("visible"):
        raise UIActionError("army selection did not open the army HUD")


def open_recruitment() -> dict[str, Any]:
    docker = dump("recuitment_docker")
    if not docker or not docker.get("visible"):
        click("button_recruitment")  # toggles; only click when closed
    listing = dump("recuitment_list", depth=6, max_children=60)
    if not listing or not listing.get("visible"):
        # docker can report visible with no list (seen at turn start): toggle until the list shows
        for _ in range(2):
            click("button_recruitment")
            listing = dump("recuitment_list", depth=6, max_children=60)
            if listing and listing.get("visible"):
                break
    if not listing or not listing.get("visible"):
        raise UIActionError("recruitment panel did not open (army outside own territory?)")
    return listing


def recruit_options(cqi: int) -> list[dict[str, Any]]:
    select_army(cqi)
    listing = open_recruitment()
    options = []
    for listview in _kids(listing):
        for clip in _kids(listview):
            for box in _kids(clip):
                for card in _kids(box):
                    cid = card.get("id") or ""
                    if not cid.endswith("_recruitable"):
                        continue
                    info = {"unit_key": cid[: -len("_recruitable")], "state": card.get("state")}
                    for part in _kids(card):
                        if part.get("id") == "RecruitmentCost":
                            for cost in _kids(part):
                                if cost.get("id") == "Cost":
                                    info["cost"] = int(cost["text"]) if str(cost.get("text", "")).isdigit() else cost.get("text")
                        elif part.get("id") == "Turns":
                            info["turns"] = part.get("text")
                        elif part.get("id") == "max_units":
                            info["available"] = part.get("text")
                    options.append(info)
    return options


def recruit(cqi: int, unit_key: str) -> dict[str, Any]:
    if not KEY_RE.match(unit_key):
        raise UIActionError("bad unit key")
    options = {o["unit_key"]: o for o in recruit_options(cqi)}
    if unit_key not in options:
        raise UIActionError(f"{unit_key} not recruitable by army {cqi}; options: {sorted(options)}")
    option = options[unit_key]
    if option.get("state") != "active":
        raise UIActionError(f"{unit_key} card is {option.get('state')} (cannot afford / slots full?)")
    count_before = (dump("dy_unit_count") or {}).get("text")
    money_before = treasury()
    click(f"{unit_key}_recruitable")
    money_after = treasury()
    count_after = (dump("dy_unit_count") or {}).get("text")
    expected = option.get("cost")
    verified = isinstance(expected, int) and money_before - money_after == expected
    return {
        "ok": verified, "army_cqi": cqi, "unit_key": unit_key, "cost": expected,
        "treasury_before": money_before, "treasury_after": money_after,
        "unit_count_before": count_before, "unit_count_after": count_after,
    }


# Modal panels that block end turn, with the button that dismisses them without side effects.
BLOCKING_PANELS = {
    "unit_exchange": "unit_exchange/hud_center_docker/button_cancel",  # opens when armies meet
    # the lists on the right side
    "events_dropdown": "events_dropdown/panel/button_close",
    "regions_dropdown": "regions_dropdown/panel/button_close",
    "units_dropdown": "units_dropdown/panel/button_close",
    "factions_dropdown": "factions_dropdown/panel/button_close",
}


def panel_open(panel: str) -> bool:
    """The dropdown lists are always visible themselves; only their inner panel opens and closes."""
    return not panel.endswith("_dropdown") or bool((dump(f"{panel}/panel") or {}).get("visible"))


def close_blocking_panels() -> list[str]:
    closed = []
    top = dump("", 1, 80) or {}
    visible = {k.get("id") for k in _kids(top) if k.get("visible")}
    for panel, button in BLOCKING_PANELS.items():
        if panel in visible and panel_open(panel):
            click(button)
            closed.append(panel)
    return closed


EVENT_CHOICE_IDS = ("assist_button1", "assist_button2", "decline_button",
                    "choice_button_1", "choice_button_2", "choice_button_3", "choice_button_4")
# A dilemma has one dilemma_button per window; the option name is the window.
DILEMMA_WINDOW_RE = re.compile(r"^dilemma([1-4])_window$")


def read_event() -> dict[str, Any] | None:
    """The open event message window, if any: title and the visible choice buttons."""
    top = dump("", 1, 80) or {}
    if "events" not in {k.get("id") for k in _kids(top) if k.get("visible")}:
        return None
    tree = dump("events", depth=8, max_children=40) or {}
    titles: list[str] = []
    choices: list[dict[str, Any]] = []
    has_accept = False

    def walk(node: dict[str, Any]) -> None:
        nonlocal has_accept
        if not node.get("visible"):
            return
        nid = node.get("id")
        if nid in ("dy_title", "tx_title") and node.get("text"):
            titles.append(node["text"])
        if nid == "button_accept" and node.get("state") in ("active", "hover"):
            has_accept = True
        button = None
        if DILEMMA_WINDOW_RE.match(nid or ""):
            button = next((b for t in _kids(node) for b in _kids(t) if b.get("id") == "dilemma_button"), None)
        if (nid in EVENT_CHOICE_IDS and node.get("state") in ("active", "hover")) or (
                button and button.get("visible") and button.get("state") in ("active", "hover")):
            texts = []

            def collect(n: dict[str, Any]) -> None:
                if n.get("visible") and n.get("text"):
                    texts.append(n["text"])
                for k in _kids(n):
                    collect(k)

            collect(node)
            choices.append({"option": nid, "text": " ".join(texts)})
        for kid in _kids(node):
            walk(kid)

    walk(tree)
    return {"titles": titles, "choices": choices, "has_accept": has_accept}


def dismiss_info_events(limit: int = 10) -> list[str]:
    """Accept plain information events (no choices). Stops at the first event that needs a decision."""
    seen = []
    for _ in range(limit):
        ev = read_event()
        if not ev or ev["choices"] or not ev["has_accept"]:
            break
        click("events/button_accept")
        seen.append(" / ".join(ev["titles"]))
    return seen


def choose_event(option: str) -> dict[str, Any]:
    dilemma = DILEMMA_WINDOW_RE.match(option)
    if option not in EVENT_CHOICE_IDS and not dilemma:
        raise UIActionError(f"unknown event option {option}")
    ev = read_event()
    if not ev or option not in {c["option"] for c in ev["choices"]}:
        raise UIActionError(f"option {option} not offered by the open event")
    click(f"events/event_dilemma/{option}/dilemma{dilemma[1]}_template/dilemma_button" if dilemma
          else f"events/{option}")
    after = read_event()
    return {"ok": after is None or after != ev, "chosen": option, "event": ev["titles"]}


def _list_items(node: dict[str, Any] | None) -> list[str]:
    """Visible diplomacy list entries as 'Label amount' strings."""
    out: list[str] = []

    def walk(n: dict[str, Any]) -> None:
        if not n.get("visible"):
            return
        if (n.get("id") or "").startswith("diplomatic_list_button_"):
            texts: list[str] = []

            def collect(m: dict[str, Any]) -> None:
                if m.get("visible") and m.get("text"):
                    texts.append(str(m["text"]))
                for k in _kids(m):
                    collect(k)

            collect(n)
            out.append(" ".join(texts))
            return
        for k in _kids(n):
            walk(k)

    if node:
        walk(node)
    return out


def read_diplomacy_offer() -> dict[str, Any] | None:
    """An AI diplomacy proposal waiting for our answer (blocks the AI turn), or None."""
    top = dump("", 1, 80) or {}
    if "diplomacy_dropdown" not in {k.get("id") for k in _kids(top) if k.get("visible")}:
        return None
    buttons = dump("offers_list_panel/button_set2", depth=1) or {}
    if not buttons.get("visible") or not any(
        k.get("id") == "button_accept" and k.get("visible") for k in _kids(buttons)
    ):
        return None
    title = dump("faction_right_status_panel/faction_title") or {}
    speech = dump("faction_right_status_panel/speech_bubble/dy_text") or {}
    return {
        "from_faction_name": title.get("text"),
        "they_demand": _list_items(dump("your_offers", depth=8, max_children=30)),
        "they_offer": _list_items(dump("their_offers", depth=8, max_children=30)),
        "speech": speech.get("text"),
    }


def acknowledge_war_declaration() -> str | None:
    """A declaration has two successive pages sharing the same OK button."""
    panel = "diplomacy_dropdown/subpanel_group/war_declared"
    if not (dump(panel) or {}).get("visible"):
        return None
    state = (dump(panel + "/tx_header") or {}).get("state")
    if state not in ("declare_war", "war_declared"):
        return None
    click(panel + "/button_ok_war_declared")
    return state


def dismiss_diplomacy_reply() -> str | None:
    """Close the AI's reply screen (button_set3 'OK') shown after we answer a proposal."""
    top = dump("", 1, 80) or {}
    if "diplomacy_dropdown" not in {k.get("id") for k in _kids(top) if k.get("visible")}:
        return None
    buttons = dump("offers_list_panel/button_set3", depth=1) or {}
    if not buttons.get("visible"):
        return None
    speech = (dump("faction_right_status_panel/speech_bubble/dy_text") or {}).get("text")
    click("offers_list_panel/button_set3/button_accept")
    return speech


def respond_diplomacy_offer(accept: bool) -> dict[str, Any]:
    offer = read_diplomacy_offer()
    if offer is None:
        raise UIActionError("no diplomacy offer open")
    click("offers_list_panel/button_set2/" + ("button_accept" if accept else "button_cancel"))
    time.sleep(STEP_DELAY_S)
    reply = dismiss_diplomacy_reply()
    return {"ok": read_diplomacy_offer() != offer, "accepted": accept, "offer": offer, "their_reply": reply}


def _visible_top() -> set[str]:
    top = dump("", 1, 80) or {}
    return {k.get("id") for k in _kids(top) if k.get("visible")}


def read_pre_battle() -> dict[str, Any] | None:
    """The pre-battle popup (blocks the turn until answered), or None."""
    if "popup_pre_battle" not in _visible_top():
        return None
    tree = dump("popup_pre_battle", depth=8, max_children=40) or {}
    info: dict[str, Any] = {"buttons": [], "deployed": [], "reinforcing": [], "armies": []}

    def walk(n: dict[str, Any]) -> None:
        if not n.get("visible"):
            return
        nid, text = n.get("id"), n.get("text")
        if nid in ("dy_location", "dy_terrain", "dy_description", "tx_battle_type") and text:
            info[nid] = text
        if nid in ("button_attack", "button_autoresolve", "button_retreat") and n.get("state") == "active":
            info["buttons"].append(nid)
        if nid == "dy_deployed" and text:
            info["deployed"].append(text)
        if nid == "dy_reinforcing" and text:
            info["reinforcing"].append(text)
        if nid == "dy_army" and text:
            info["armies"].append(text)
        for k in _kids(n):
            walk(k)

    walk(tree)
    # first value is ours ("Your Forces" panel precedes "Enemy Forces")
    return info


def resolve_pre_battle(choice: str, stance: str = "balanced") -> dict[str, Any]:
    """choice: autoresolve | retreat (manual battles are Phase 8).
    Autoresolve opens `autoresolve_panel` asking for aggressive|balanced|defensive."""
    if stance not in ("aggressive", "balanced", "defensive"):
        raise UIActionError("stance must be aggressive, balanced or defensive")
    if choice not in ("autoresolve", "retreat"):
        raise UIActionError("choice must be autoresolve or retreat")
    info = read_pre_battle()
    if not info:
        raise UIActionError("no pre-battle popup")
    button = f"button_{choice}"
    panel = dump("autoresolve_panel")
    if button not in info["buttons"] and not (panel and panel.get("visible") and choice == "autoresolve"):
        raise UIActionError(f"{button} not available: {info['buttons']}")
    if not (panel and panel.get("visible")):
        click(f"popup_pre_battle/{button}")
    if choice == "autoresolve":
        panel = dump("autoresolve_panel")
        if panel and panel.get("visible"):
            click(f"autoresolve_panel/button_{stance}")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and read_pre_battle() is not None:
        time.sleep(1.0)
    return {"ok": read_pre_battle() is None, "choice": choice, "stance": stance, "battle": info,
            "visible_after": sorted(_visible_top())}


def dismiss_battle_results() -> str | None:
    """Close popup_battle_results; returns the result text (e.g. 'Decisive Defeat')."""
    if "popup_battle_results" not in _visible_top():
        return None
    result = (dump("tx_battle_results") or {}).get("text")
    # After a victory with captives the game shows release, enslave and kill in place of the dismiss button.
    captives = dump("popup_battle_results/button_set_win", depth=0)
    if captives and captives.get("visible"):
        click("popup_battle_results/button_set_win/button_release")
    else:
        click("popup_battle_results/button_dismiss")
    return result


TECH_CATEGORIES = ("military", "civil", "cavalry", "siege", "infantry", "economy", "philosophy", "naval")


def open_technology(category: str | None = None) -> None:
    panel = dump("technology_panel")
    if not panel or not panel.get("visible"):
        click("button_technology")
    if category:
        if category not in TECH_CATEGORIES:
            raise UIActionError(f"unknown category {category}")
        button = f"{category}_button"
        if dump(button) is None:
            raise UIActionError(f"category {category} is locked or absent")
        click(button)


def research_options(category: str | None = None) -> list[dict[str, Any]]:
    """Tech cards visible in the open category: id, state (active=researchable, researching, ...)."""
    open_technology(category)
    tree = dump("technology_panel", depth=8, max_children=40) or {}
    cards: list[dict[str, Any]] = []

    def walk(node: dict[str, Any]) -> None:
        cid = node.get("id") or ""
        if cid.startswith("rom_") and node.get("visible") and node.get("state"):
            cards.append({"tech_key": cid, "state": node.get("state")})
        for kid in _kids(node):
            walk(kid)

    walk(tree)
    return cards


def research(tech_key: str, category: str | None = None) -> dict[str, Any]:
    if not KEY_RE.match(tech_key):
        raise UIActionError("bad tech key")
    open_technology(category)
    card = dump(tech_key)
    if card is None:
        raise UIActionError(f"tech card {tech_key} not found (wrong category?)")
    if card.get("state") != "active":
        raise UIActionError(f"tech card {tech_key} is {card.get('state')}, not researchable")
    before = next(f for f in request("state", timeout_s=60)["factions"] if f.get("is_human"))
    click(tech_key)
    after = next(f for f in request("state", timeout_s=60)["factions"] if f.get("is_human"))
    card_after = dump(tech_key) or {}
    ok = after.get("research_queue_idle") is False and card_after.get("state") == "researching"
    return {"ok": ok, "tech_key": tech_key, "idle_before": before.get("research_queue_idle"),
            "idle_after": after.get("research_queue_idle"), "card_state": card_after.get("state")}


def main(argv: list[str]) -> int:
    if len(argv) >= 1 and argv[0] == "research_options":
        print(json.dumps(research_options(argv[1] if len(argv) > 1 else None), indent=1))
        return 0
    if len(argv) >= 2 and argv[0] == "research":
        result = research(argv[1], argv[2] if len(argv) > 2 else None)
        print(json.dumps(result, indent=1))
        return 0 if result["ok"] else 1
    if len(argv) >= 2 and argv[0] == "recruit_options":
        print(json.dumps(recruit_options(int(argv[1])), indent=1))
        return 0
    if len(argv) >= 3 and argv[0] == "recruit":
        result = recruit(int(argv[1]), argv[2])
        print(json.dumps(result, indent=1))
        return 0 if result["ok"] else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
