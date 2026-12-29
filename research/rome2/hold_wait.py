"""Test harness: auto-handle the human side's popups and wait until an LLM faction is held."""
import sys, time, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bridge.client import request
from bridge import ui_actions
end_player_turn = "--end-player-turn" in sys.argv
t0 = time.monotonic()
while time.monotonic() - t0 < 900:
    time.sleep(2)
    try:
        h = request("hold_status")
        s = request("state", timeout_s=60)
    except TimeoutError:
        continue
    if h.get("active"):
        time.sleep(4)
        h = request("hold_status")
        print(round(time.monotonic() - t0), "HELD", json.dumps(h["active"]), h["log"][-4:]); break
    if ui_actions.read_pre_battle():
        print("human-side battle -> autoresolve", ui_actions.resolve_pre_battle("autoresolve", "balanced")["ok"])
    if ui_actions.read_diplomacy_offer():
        print("human-side offer -> decline", ui_actions.respond_diplomacy_offer(False)["ok"])
    for fn in (ui_actions.dismiss_battle_results, ui_actions.dismiss_diplomacy_reply, ui_actions.dismiss_info_events, ui_actions.close_blocking_panels):
        try:
            r = fn()
            if r: print("dismissed", r)
        except Exception:
            pass
    if s.get("is_player_turn") and end_player_turn:
        print("player turn", s["turn"], "-> end_turn"); request("cmd", "name=end_turn"); time.sleep(5)
