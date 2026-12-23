"""Run five observer turns on the launcher's disposable Arverni save, leaving teardown to launch_rome2."""
import argparse
import json
import os
import re
from pathlib import Path
import shutil
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bridge.client import ipc_dir, request
from bridge import ui_actions as ui
from game_controler.rome2_paths import NEW_CAMPAIGNS, save_dir
from ai_agent.faction_ai import watch_turns as wt

PLAYER = "rom_arverni"


def snapshot(folder):
    wt.refresh_live_state()
    state = json.loads(wt.DEFAULT_STATE_FILE.read_text(encoding="utf-8"))
    if state["player_faction"] != PLAYER or not state["is_player_turn"]:
        raise RuntimeError("expected disposable observer turn")
    shutil.copy2(wt.DEFAULT_STATE_FILE, folder / f"turn_{state['turn']:03}.json")
    return state


def run(folder, keys, prior=None, *, llm_construction=False):
    global PLAYER
    launch = json.loads((ipc_dir() / "last_launch.json").read_text())
    fresh = NEW_CAMPAIGNS.get(launch.get("new_campaign"))
    if launch["clean_exit"] or (not fresh and not re.fullmatch(r"llm_test_Arverni_test(?:_[0-9]+)?[.]save", launch["save"] or "")):
        raise RuntimeError("requires disposable Arverni or a fresh launcher campaign")
    PLAYER = fresh[1] if fresh else "rom_arverni"
    folder.mkdir(parents=True, exist_ok=False)
    os.environ["ATTILA_PROMPT_DUMP_DIR"] = str(folder / "prompts")
    state = snapshot(folder)
    if fresh and state["campaign_name"] != fresh[0]:
        raise RuntimeError("unexpected campaign")
    factions = {f["key"]: f for f in state["factions"]}
    if not keys or len(set(keys)) != len(keys) or any(factions[k].get("is_human") is not False for k in keys):
        raise ValueError("watch distinct AI factions only")
    def keep_observer_at_peace(view):
        observer = next(f for f in view["factions"] if f["key"] == PLAYER)
        if not observer["at_war_with"]:
            return view
        for enemy in observer["at_war_with"]:
            print("observer peace", request("cmd", "name=make_peace;target=" + enemy))
        refreshed = snapshot(folder)
        if next(f for f in refreshed["factions"] if f["key"] == PLAYER)["at_war_with"]:
            raise RuntimeError("observer peace failed")
        return refreshed

    state = keep_observer_at_peace(state)
    start = state["turn"]
    stop = threading.Event()
    ready = set()
    result = {}
    memory = folder / "memory"
    if prior:
        if not (prior / f"turn_{start:03}.json").exists():
            raise ValueError("missing prior observer checkpoint")
        shutil.copytree(prior / "memory", memory)
    wt.sw_write.enable_serialized_writes(True, ack_timeout_s=12.0)

    def record(name, row):
        with (folder / name).open("a", encoding="utf-8") as file:
            print(json.dumps(row, default=str, ensure_ascii=False), file=file)

    def event(row):
        record("events.jsonl", row)
        if row["event"] == "hold_armed":
            ready.add(row["faction_key"])

    def watch():
        result.update(wt.watch_turns(
            agent="codex", model="gpt-6-luna", thinking="low", faction_key=keys[0],
            player_faction_key=PLAYER, max_turns=5 * len(keys), stop_event=stop,
            memory_file=memory / (keys[0] + ".json"), prompt_file=wt.config.default_prompt_path(keys[0]),
            additional_factions={k: (wt.config.default_prompt_path(k), memory / (k + ".json")) for k in keys[1:]},
            native_construction=not llm_construction, lock_native_diplomacy=False, directed_movement=True,
            auto_diplomacy="decline", on_event_fn=event, on_turn_fn=lambda r: record("turns.jsonl", r),
            on_audit_fn=lambda r: record("audit.jsonl", r)))
        print("watcher", result.get("status"), result.get("reason"), result.get("turns_handled"))

    thread = threading.Thread(target=watch)
    previous_observer = wt.config.PEACEFUL_OBSERVER_FACTION
    wt.config.PEACEFUL_OBSERVER_FACTION = PLAYER
    thread.start()
    try:
        deadline = time.monotonic() + 60
        while not ready.issuperset(keys):
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("watcher failed to arm")
            time.sleep(.5)
        for turn in range(start, start + 5):
            if not thread.is_alive():
                raise RuntimeError("watcher stopped early")
            print("observer", turn, ui.close_blocking_panels(), ui.dismiss_info_events())
            if ui.read_event():
                raise RuntimeError("observer choice pending")
            print(request("cmd", "name=end_turn"))
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                if not thread.is_alive() and result.get("status") != "completed":
                    raise RuntimeError("watcher failed")
                status = request("turn_status")
                if status.get("is_player_turn") and status["turn"] == turn + 1:
                    break
                visible = ui._visible_top()
                if "unit_exchange" in visible:
                    print(ui.close_blocking_panels())
                if "diplomacy_dropdown" in visible:
                    page = ui.acknowledge_war_declaration()
                    if page:
                        print("war notice", page)
                    elif thread.is_alive():
                        # The writer handles negotiations until the final release.
                        pass
                    elif ui.read_diplomacy_offer():
                        print(ui.respond_diplomacy_offer(False))
                    else:
                        print(ui.dismiss_diplomacy_reply())
                if "events" in visible:
                    print(ui.dismiss_info_events())
                time.sleep(1)
            else:
                raise TimeoutError("observer did not regain control")
            state = keep_observer_at_peace(snapshot(folder))
            print("readback", state["turn"], [(f["key"], f["treasury"], f["regions"]) for f in state["factions"] if f["key"] in keys])
            auto = save_dir() / "auto_save.save"
            if auto.exists():
                shutil.copy2(auto, folder / "latest_autosave.save")
        thread.join(30)
    finally:
        stop.set()
        thread.join(45)
        wt.config.PEACEFUL_OBSERVER_FACTION = previous_observer
        (folder / "result.json").write_text(json.dumps(result, default=str), encoding="utf-8")
        print("joined", not thread.is_alive(), request("debug_hooks"))
    if result.get("status") != "completed" or result.get("turns_handled") != 5 * len(keys):
        raise RuntimeError("incomplete block")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("factions", nargs="+")
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--llm-construction", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.label):
        parser.error("Use a new label with letters, digits, underscores or hyphens.")
    run(ROOT / "research/rome2/dumps" / args.label, args.factions, args.prior, llm_construction=args.llm_construction)
