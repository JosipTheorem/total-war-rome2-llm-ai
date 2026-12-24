"""ROME II campaign launcher and F9 court companion. Run with python -m campaign_data.launcher.rome2."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import queue
import re
import threading
import tkinter as tk
from tkinter import ttk

from ai_agent.faction_ai import diplomatic_chat, watch_turns as wt
from bridge.client import answer_peace, request
from campaign_data.launcher import look, overlay
from game_controler import launch_rome2
from game_controler.rome2_paths import is_rome2_running

PROFILES = Path(__file__).parent / "profiles" / "rome2"


def rivals(state, keys):
    player = state.get("player_faction")
    factions = {f["key"]: f for f in state["factions"]}
    if not player or factions.get(player, {}).get("is_human") is not True:
        raise ValueError("The bridge could not identify your faction.")
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("Select one or more distinct rival factions.")
    for key in keys:
        if key == player or factions.get(key, {}).get("is_human") is not False:
            raise ValueError(f"{key} is not an active AI faction.")
    return player


def companion(folder, state, keys, settings):
    player = rivals(state, keys)
    chat = folder / "chat"
    memory = folder / "memory"
    root = tk.Tk()
    root.title("ROME II · Rival courts")
    root.geometry("520x340")
    look.theme(root)
    look.banner(root, "Rival courts", size=15).pack(fill="x")
    status = tk.StringVar(value="Connecting to the campaign…")
    events = queue.Queue()
    stop = threading.Event()
    court = keys[0]
    hotkey = overlay.GlobalHotkey(lambda: events.put(("toggle", None)))
    courts = [(k, k.removeprefix("rom_").replace("_", " ").title(), 0) for k in keys]

    def select(key):
        nonlocal court
        if key in keys:
            court = key

    def send(text):
        if stop.is_set() or not worker.is_alive():
            return False
        diplomatic_chat.send(chat, player, court, text)
        return True

    def borderless():
        _, message = overlay.apply_borderless_attila()
        status.set(message)

    panel = overlay.DiplomacyOverlay(root, on_select_court=select, on_send=send,
                                     on_borderless=borderless, hotkey_label_fn=lambda: "F9")

    def watch():
        try:
            wt.sw_write.enable_serialized_writes(True, ack_timeout_s=12.0)
            report = wt.watch_turns(
                **settings, faction_key=keys[0], player_faction_key=player, stop_event=stop,
                prompt_file=wt.config.default_prompt_path(keys[0]), memory_file=memory / (keys[0] + ".json"),
                additional_factions={k: (wt.config.default_prompt_path(k), memory / (k + ".json")) for k in keys[1:]},
                chat_dir=chat, interactive=True, directed_movement=True, native_construction=False,
                lock_native_diplomacy=True, on_event_fn=lambda e: events.put(("event", e)),
            )
            events.put(("done", report.get("reason") or report["status"]))
        except Exception as exc:
            events.put(("done", str(exc)))

    worker = threading.Thread(target=watch, name="rome2-watcher")

    decisions = queue.Queue()
    pending = None

    def offers():
        while not stop.is_set() and worker.is_alive():
            try:
                try:
                    args = decisions.get(timeout=2)
                except queue.Empty:
                    args = ""
                response = (answer_peace(*args, timeout_s=6) if args
                            else request("peace_offers", "", timeout_s=6))
                if response.get("ok"):
                    events.put(("peace", response))
                elif args:
                    events.put(("peace", {"error": response.get("error") or "This offer is no longer available."}))
            except (TimeoutError, OSError):
                if args:
                    events.put(("peace", {"error": "No reply. Check the treaty in game."}))

    def decide(choice):
        nonlocal pending
        if pending and worker.is_alive():
            decisions.put((pending["id"], choice))
            pending = None
            offer_text.set("Waiting for the campaign…")
            for button in buttons:
                button.state(["disabled"])

    def close():
        stop.set()
        hotkey.stop()
        panel.hide()
        if worker.is_alive():
            status.set("Releasing held turns before closing…")
            root.after(300, close)
        else:
            panel.destroy()
            root.destroy()

    def poll():
        nonlocal pending
        while not events.empty():
            kind, data = events.get_nowait()
            if kind == "toggle" and worker.is_alive():
                panel.toggle()
            elif kind == "peace":
                pending = next((o for o in data.get("offers", []) if o["target"] == player), None)
                if pending:
                    offer_text.set(f"{pending['source']} offers peace without payment.")
                elif data.get("decision"):
                    offer_text.set("Peace decision sent. Check the treaty in game.")
                else:
                    offer_text.set(data.get("error", "No pending peace offers."))
                for button in buttons:
                    button.state(["!disabled" if pending else "disabled"])
            elif kind == "done":
                status.set("Watcher stopped. " + str(data))
                hotkey.stop()
            elif kind == "event":
                if data["event"] == "turn_held":
                    status.set(f"Turn {data['turn']} · {data['faction_key']} is planning")
                elif data["event"] in ("hold_armed", "turn_released"):
                    status.set("Watching rival turns. You control your own faction.")
        if panel.is_visible:
            panel.sync(courts=courts, selected_key=court, messages=diplomatic_chat.thread(chat, player, court)[-24:],
                       hint=status.get(), can_send=worker.is_alive() and not stop.is_set())
        root.after(250, poll)

    frame = ttk.Frame(root, padding=18)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=f"Playing {player}", style="Heading.TLabel").pack(anchor="w")
    ttk.Label(frame, text=", ".join(name for _, name, _ in courts), wraplength=430).pack(anchor="w")
    ttk.Label(frame, textvariable=status, wraplength=430).pack(anchor="w", pady=12)
    offer_text = tk.StringVar(value="No pending peace offers.")
    ttk.Label(frame, textvariable=offer_text).pack(anchor="w")
    actions = ttk.Frame(frame)
    actions.pack(fill="x", pady=6)
    buttons = [ttk.Button(actions, text=choice.title(), command=lambda c=choice: decide(c))
               for choice in ("accept", "decline")]
    for button in buttons:
        button.state(["disabled"])
        button.pack(side="left", padx=2)
    ttk.Button(frame, text="Open court chat (F9)", command=panel.toggle).pack(side="left")
    ttk.Button(frame, text="Stop watcher", command=close).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", close)
    hotkey.start("F9")
    worker.start()
    threading.Thread(target=offers, daemon=True).start()
    poll()
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", help="Launch a disposable copy of a ROME II save. Omit to attach.")
    parser.add_argument("--profile", default="default", help="Use a distinct profile for each campaign.")
    parser.add_argument("--factions", nargs="+", help="AI faction keys, e.g. rom_aedui rom_sequani")
    parser.add_argument("--agent", choices=("codex", "claude", "ollama", "agy"))
    parser.add_argument("--model")
    parser.add_argument("--thinking")
    parser.add_argument("--list-factions", action="store_true")
    parser.add_argument("--check", action="store_true", help="Validate the campaign and rivals without starting a watcher.")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.profile):
        parser.error("Use letters, digits, hyphens and underscores in profile names.")
    if args.save:
        if Path(args.save).name != args.save or not args.save.lower().endswith(".save"):
            parser.error("Specify the save filename only.")
        if launch_rome2.main(["--save", args.save]):
            return 1
    if not is_rome2_running():
        parser.error("Launch a campaign with --save or attach to a running bridge campaign.")
    hooks = request("debug_hooks")
    if hooks.get("current_writer_tt_hooks") != 1 or hooks.get("pending_count") != 0:
        parser.error("Expected one idle writer. Stop any other watcher first.")
    wt.refresh_live_state()
    state = json.loads(wt.DEFAULT_STATE_FILE.read_text(encoding="utf-8"))
    if args.list_factions:
        print("Player", state["player_faction"])
        print(*sorted(f["key"] for f in state["factions"] if f.get("is_human") is False), sep="\n")
        return 0
    folder = PROFILES / args.profile
    path = folder / "profile.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    keys = args.factions or old.get("factions", [])
    player = rivals(state, keys)
    if old and (old["player"] != player or old["campaign"] != state["campaign_name"]):
        parser.error("Use a separate profile for this player or campaign.")
    settings = old.get("settings", {"agent": "codex", "model": "gpt-6-luna", "thinking": "low"})
    if args.agent and args.agent != settings["agent"]:
        settings = {"agent": args.agent, "model": None, "thinking": None}
    for key in ("model", "thinking"):
        if getattr(args, key):
            settings[key] = getattr(args, key)
    profile = dict(player=player, campaign=state["campaign_name"], settings=settings, factions=keys)
    print(json.dumps(profile, indent=2))
    if not args.check:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
        companion(folder, state, keys, settings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
