"""Summarise one finished block of the long filmed run and build contact sheets for visual review.

Usage: python video/review_block.py <run_dir> <block_end_turn> [--block 5] [--sheets <dir>] [--factions a,b]
Prints End Turn timings, per-faction orders/errors/hold times, region changes, treasury and
capture checks for turns (end-block, end], and writes frames_<end>.jpg + pan_<end>.jpg sheets.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import obs_auto_film as obs_mod  # noqa: E402

def _faction(snap: dict, key: str) -> dict:
    for field in ("factions", "faction_states", "watched_factions"):
        val = snap.get(field)
        if isinstance(val, dict) and key in val:
            return val[key]
        if isinstance(val, list):
            for item in val:
                if isinstance(item, dict) and key in (item.get("key"), item.get("faction_key")):
                    return item
    return {}


def _regions(fac: dict) -> set[str]:
    out = set()
    for r in fac.get("regions") or []:
        out.add(r if isinstance(r, str) else str(r.get("key") or r.get("region_key")))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("end_turn", type=int)
    ap.add_argument("--block", type=int, default=5)
    ap.add_argument("--sheets", type=Path, default=None)
    ap.add_argument("--factions", default="", help="Comma-separated faction keys (default: every faction that played in the run).")
    args = ap.parse_args()
    run, end, start = args.run_dir, args.end_turn, args.end_turn - args.block

    ends = [e for e in json.loads((run / "end_turns.json").read_text(encoding="utf-8")) if start <= e["from"] < end]
    print("END TURNS:", [(e["from"], e["to"], e["status"], e["seconds"]) for e in ends])

    reports, played = [], []
    jl = run / "turn_reports.jsonl"
    if jl.exists():
        for line in jl.read_text(encoding="utf-8").splitlines():
            try:
                rep = json.loads(line)
            except ValueError:
                continue
            if rep.get("faction_key") and rep["faction_key"] not in played:
                played.append(rep["faction_key"])
            if start <= int(rep.get("turn") or 0) < end:
                reports.append(rep)
    factions = tuple(f.strip() for f in args.factions.split(",") if f.strip()) or tuple(played)
    for fk in factions:
        reps = [r for r in reports if r.get("faction_key") == fk]
        print(f"{fk}: turns={sorted(r.get('turn') for r in reps)} valid={sum(len(r.get('valid_orders') or []) for r in reps)} "
              f"rejected={sum(len(r.get('rejected_orders') or []) for r in reps)} errors={[r.get('error') for r in reps if r.get('error')]} "
              f"held={[round(float(r.get('held_seconds') or 0), 1) for r in reps]}")
        for r in reps:
            print(f"   T{r.get('turn')}: {(r.get('thought_summary') or '').replace(chr(10), ' ')[:230]}")

    prev = None
    for t in range(start, end + 1):
        p = run / "snapshots" / f"turn_{t:03d}.json"
        if not p.exists():
            continue
        snap = json.loads(p.read_text(encoding="utf-8"))
        row = []
        cur: dict[str, set[str]] = {}
        for fk in factions:
            fac = _faction(snap, fk)
            regs = _regions(fac)
            change = ""
            if prev is not None:
                lost, gained = prev[fk] - regs, regs - prev[fk]
                change = (f" LOST {sorted(lost)}" if lost else "") + (f" GAINED {sorted(gained)}" if gained else "")
            row.append(f"{fk.split('_fact_')[-1]} regions={len(regs)} gold={fac.get('treasury')}{change}")
            cur[fk] = regs
        prev = cur
        print(f"T{t}: " + " | ".join(row))

    caps = [c for c in json.loads((run / "captures.json").read_text(encoding="utf-8")) if start < int(c.get("turn") or 0) <= end]
    for c in caps:
        print("CAPTURE", {k: c.get(k) for k in ("turn", "popups", "frame_ok", "colour_score", "repaints", "map_open", "map_closed_after", "bridge_ok_after_map", "error")})

    if args.sheets:
        args.sheets.mkdir(parents=True, exist_ok=True)
        ff = obs_mod.find_ffmpeg()
        frames = [run / "strategic_frames" / f"turn_{t:03d}.png" for t in range(start + 1, end + 1)]
        frames = [f for f in frames if f.exists()]
        if frames:
            inputs = sum((["-i", str(f)] for f in frames), [])
            scaled = "".join(f"[{i}]scale=853:-1[s{i}];" for i in range(len(frames)))
            while len(frames) % 3:
                frames.append(frames[-1])
                inputs += ["-i", str(frames[-1])]
                scaled += f"[{len(frames) - 1}]scale=853:-1[s{len(frames) - 1}];"
            rows = []
            for r in range(len(frames) // 3):
                scaled += f"[s{3 * r}][s{3 * r + 1}][s{3 * r + 2}]hstack=3[r{r}];"
                rows.append(f"[r{r}]")
            graph = scaled + ("".join(rows) + f"vstack={len(rows)}" if len(rows) > 1 else rows[0].strip("[]").join(["[", "]"]) + "null")
            out = args.sheets / f"frames_{end:03d}.jpg"
            subprocess.run([ff, "-v", "error", "-y", *inputs, "-filter_complex", graph, str(out)], check=False)
            print("SHEET", out)
        pans = sorted(run.glob(f"pan_turn_{end:03d}*.mp4"))
        for pan in pans:
            stills = []
            for i, ts in enumerate((1, 3.5, 6, 8.5)):
                st = args.sheets / f"_{pan.stem}_{i}.jpg"
                if st.exists():
                    st.unlink()
                subprocess.run([ff, "-v", "error", "-y", "-ss", str(ts), "-i", str(pan), "-frames:v", "1", "-vf", "scale=640:-1", str(st)], check=False)
                if st.exists():
                    stills.append(st)
            if len(stills) == 4:
                out = args.sheets / f"{pan.stem}.jpg"
                subprocess.run([ff, "-v", "error", "-y", *sum((["-i", str(s)] for s in stills), []),
                                "-filter_complex", "[0][1]hstack[t];[2][3]hstack[b];[t][b]vstack", str(out)], check=False)
                print("SHEET", out, f"({pan.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
