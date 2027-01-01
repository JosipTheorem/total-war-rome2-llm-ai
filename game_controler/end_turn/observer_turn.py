"""End the observer's turn in an unattended ROME II match and answer every popup it gets.

ROME II buttons cannot be clicked from Lua, so ATTILA's `run_end_turn` popup answers do not work here.
Used by the film runner and by campaign_data/live_test/run_live_test.py.
"""

from __future__ import annotations

import time
from typing import Any

from bridge import client as bridge_client, ui_actions
from game_controler import rome2_paths


def clear_popups(log: list[dict[str, Any]], turn: int) -> list[str]:
    """Dismiss any human observer popups via llm_bridge (never touching state_writer/command.json)."""
    handled: list[str] = []
    for _ in range(4):
        if not rome2_paths.is_rome2_running():  # every request below would wait for its full timeout
            raise RuntimeError("ROME II is no longer running")
        did = False
        try:
            seen = ui_actions.dismiss_info_events(limit=6)
            if seen:
                handled.extend(f"info:{s[:40]}" for s in seen)
                did = True
        except Exception:
            pass
        for extra_btn in (
            "events/button_tick",
            "events/button_accept",
            "events/event_appoint_new_general/button_hire",  # our own general died: take the suggested one
            "advice_interface/button_close",
        ):
            try:
                node = ui_actions.dump(extra_btn, depth=0)
                if node and node.get("visible"):
                    ui_actions.click(extra_btn)
                    handled.append(f"btn:{extra_btn}")
                    did = True
            except Exception:
                pass
        try:
            ev = ui_actions.read_event()
            if ev and ev.get("choices"):
                opt = ev["choices"][-1]["option"]
                ui_actions.choose_event(opt)
                handled.append(f"dilemma:{opt}")
                did = True
        except Exception:
            pass
        try:
            war_st = ui_actions.acknowledge_war_declaration()
            if war_st:
                handled.append(f"war_ack:{war_st}")
                did = True
        except Exception:
            pass
        try:
            if ui_actions.dismiss_diplomacy_reply():
                handled.append("diplo_reply_ok")
                did = True
        except Exception:
            pass
        try:
            if ui_actions.read_diplomacy_offer():
                ui_actions.respond_diplomacy_offer(False)
                handled.append("diplo_offer:decline")
                did = True
        except Exception:
            pass
        try:
            if ui_actions.read_pre_battle():
                ui_actions.resolve_pre_battle("autoresolve")
                handled.append("pre_battle:autoresolve")
                did = True
        except Exception:
            pass
        try:
            res_txt = ui_actions.dismiss_battle_results()
            if res_txt is not None:
                handled.append(f"battle_results:{res_txt[:30]}")
                did = True
        except Exception:
            pass
        if not did:
            break
        time.sleep(0.6)
    if handled:
        print(f"[popups turn {turn}] {handled}", flush=True)
    log.append({"label": f"popups_turn_{turn}", "handled": handled})
    return handled


def turn_status() -> tuple[int, bool] | None:
    """(turn number, is it the observer's turn), or None while the scripts do not answer."""
    try:
        resp = bridge_client.request("state", timeout_s=15.0)
        d = resp.get("data") or resp
        turn = int(d.get("turn_number") or d.get("turn") or 0)
        return (turn, bool(d.get("is_player_turn"))) if turn else None
    except Exception:
        return None


def end_observer_turn(start_turn: int, log: list[dict[str, Any]], timeout_s: float = 900.0) -> dict[str, Any]:
    """End the observer's turn. Clicks only in the observer's own turn and again when a click did nothing."""
    started = time.monotonic()
    deadline = started + timeout_s
    clicks, next_click = 0, 0.0
    while time.monotonic() < deadline or (deadline := bridge_client.keep_waiting(deadline, started)) is not None:
        if not rome2_paths.is_rome2_running():
            return {"status": "game_exited", "turn": None, "clicks": clicks}
        try:
            clear_popups(log, start_turn)
        except RuntimeError:
            if not rome2_paths.is_rome2_running():
                return {"status": "game_exited", "turn": None, "clicks": clicks}
            raise
        now = turn_status()
        if now and now[0] > start_turn and now[1]:
            try:
                clear_popups(log, now[0])
            except RuntimeError:
                if not rome2_paths.is_rome2_running():
                    return {"status": "game_exited", "turn": None, "clicks": clicks}
                raise
            return {"status": "completed", "turn": now[0], "clicks": clicks}
        if now and now == (start_turn, True) and time.monotonic() >= next_click:
            if clicks >= 5:
                return {"status": "end_turn_ignored", "turn": None, "clicks": clicks}
            clicks += 1
            next_click = time.monotonic() + 20.0
            try:
                reply = bridge_client.request("cmd", "name=end_turn")
                if clicks > 1 or reply.get("ok") is False:
                    print(f"[end_turn] T{start_turn} try {clicks}: {str(reply)[:200]}", flush=True)
            except Exception as exc:
                print(f"[end_turn] T{start_turn} try {clicks} got no answer: {exc!r}", flush=True)
        time.sleep(2.0)
    return {"status": "timeout", "turn": None, "clicks": clicks}
