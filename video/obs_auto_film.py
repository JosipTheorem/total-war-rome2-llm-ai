"""Zero-dependency OBS WebSocket v5 helper & campaign match storyteller.

Uses Python 3.11+ standard library only (no pip packages required).
Reads OBS WebSocket port/password automatically from:
    %APPDATA%\\obs-studio\\plugin_config\\obs-websocket\\config.json

Subcommands:
    check           Test connection to OBS WebSocket and show scene/recording status.
    screenshot      Save a lossless PNG screenshot of the active OBS scene.
    record          Start or stop OBS recording (`record start` / `record stop`).
    watch-turns     Watch state_reader/state.json and auto-snap `turn_NNN.png` each turn.
    stitch          Stitch `turn_*.png` screenshots into a smooth MP4 timelapse.
    summarize-run   Parse a live_test run folder into `MATCH_STORY.md` + `match_stats.json`.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE_FILE = REPO_ROOT / "state_reader" / "state.json"
DEFAULT_OBS_WS_CONFIG = (
    Path(os.environ.get("APPDATA", ""))
    / "obs-studio"
    / "plugin_config"
    / "obs-websocket"
    / "config.json"
)
HYPERFRAMES_FFMPEG = (
    Path(os.environ.get("LOCALAPPDATA", ""))
    / "Programs"
    / "HyperFrames"
    / "resources"
    / "app.asar.unpacked"
    / "vendor"
    / "ffmpeg"
    / "win32-x64"
    / "ffmpeg.exe"
)


def load_obs_ws_config(config_path: Path = DEFAULT_OBS_WS_CONFIG) -> dict[str, Any]:
    if not config_path.exists():
        return {"server_enabled": False, "server_port": 4455, "auth_required": False, "server_password": ""}
    return json.loads(config_path.read_text(encoding="utf-8"))


def find_ffmpeg() -> str:
    on_path = shutil.which("ffmpeg")
    if on_path:
        return on_path
    if HYPERFRAMES_FFMPEG.exists():
        return str(HYPERFRAMES_FFMPEG)
    raise FileNotFoundError(
        "ffmpeg not found on PATH or inside HyperFrames. Install ffmpeg or pass --ffmpeg <path>."
    )


class OBSWebSocketClient:
    """Minimal RFC 6455 + OBS WebSocket v5 client using Python stdlib sockets only."""

    def __init__(self, host: str = "127.0.0.1", port: int = 4455, password: str = "", timeout: float = 10.0):
        self.host = host
        self.port = port
        self.password = password
        self.timeout = timeout
        self._sock: socket.socket | None = None

    def __enter__(self) -> "OBSWebSocketClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def connect(self) -> None:
        sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        sock.settimeout(self.timeout)
        self._sock = sock

        # 1. RFC 6455 HTTP Upgrade
        ws_key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        req = (
            f"GET / HTTP/1.1\r\n"
            f"Host: {self.host}:{self.port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"\r\n"
        )
        sock.sendall(req.encode("ascii"))

        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = sock.recv(4096)
            if not chunk:
                raise ConnectionError("OBS WebSocket closed during HTTP upgrade.")
            resp += chunk
        header_block = resp.split(b"\r\n\r\n", 1)[0].decode("latin-1")
        if "101 " not in header_block.splitlines()[0]:
            raise ConnectionError(f"OBS WebSocket upgrade failed: {header_block.splitlines()[0]}")

        # 2. OBS WebSocket v5 Hello (op 0)
        hello = self._recv_json()
        if hello.get("op") != 0:
            raise RuntimeError(f"Expected OBS Hello (op=0), got: {hello}")

        identify_data: dict[str, Any] = {"rpcVersion": 1, "eventSubscriptions": 0}
        auth_info = hello.get("d", {}).get("authentication")
        if auth_info:
            if not self.password:
                raise RuntimeError("OBS WebSocket requires authentication, but no password was provided.")
            secret = base64.b64encode(
                hashlib.sha256((self.password + auth_info["salt"]).encode("utf-8")).digest()
            ).decode("ascii")
            auth_str = base64.b64encode(
                hashlib.sha256((secret + auth_info["challenge"]).encode("utf-8")).digest()
            ).decode("ascii")
            identify_data["authentication"] = auth_str

        self._send_json({"op": 1, "d": identify_data})
        identified = self._recv_json()
        if identified.get("op") != 2:
            raise RuntimeError(f"OBS WebSocket authentication failed: {identified}")

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._send_frame(opcode=8, payload=b"")
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def _recv_exact(self, n: int) -> bytes:
        assert self._sock is not None
        buf = bytearray()
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("OBS WebSocket connection closed unexpectedly.")
            buf.extend(chunk)
        return bytes(buf)

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        assert self._sock is not None
        mask_key = secrets.token_bytes(4)
        header = bytearray([0x80 | (opcode & 0x0F)])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def _send_json(self, obj: dict[str, Any]) -> None:
        self._send_frame(opcode=1, payload=json.dumps(obj).encode("utf-8"))

    def _recv_json(self) -> dict[str, Any]:
        chunks = bytearray()
        while True:
            b1, b2 = self._recv_exact(2)
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask_key = self._recv_exact(4) if masked else b""
            payload = self._recv_exact(length)
            if masked:
                payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))

            if opcode == 9:  # Ping -> reply Pong
                self._send_frame(opcode=10, payload=payload)
                continue
            if opcode == 10:  # Pong
                continue
            if opcode == 8:  # Close
                raise ConnectionError(f"OBS WebSocket closed by server: {payload!r}")
            chunks.extend(payload)
            if fin:
                return json.loads(chunks.decode("utf-8"))

    def call(self, request_type: str, request_data: dict[str, Any] | None = None) -> dict[str, Any]:
        req_id = str(uuid.uuid4())
        payload: dict[str, Any] = {
            "op": 6,
            "d": {
                "requestType": request_type,
                "requestId": req_id,
            },
        }
        if request_data:
            payload["d"]["requestData"] = request_data
        self._send_json(payload)

        while True:
            msg = self._recv_json()
            if msg.get("op") != 7:
                continue
            d = msg.get("d", {})
            if d.get("requestId") != req_id:
                continue
            status = d.get("requestStatus", {})
            if not status.get("result"):
                raise RuntimeError(
                    f"OBS request '{request_type}' failed (code={status.get('code')}): {status.get('comment')}"
                )
            return d.get("responseData") or {}

    def get_current_scene(self) -> str:
        res = self.call("GetCurrentProgramScene")
        return res.get("currentProgramSceneName") or res.get("sceneName") or "Scene"

    def save_screenshot(
        self,
        out_path: Path,
        source_name: str | None = None,
        width: int | None = None,
        height: int | None = None,
    ) -> Path:
        out_path = out_path.resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        src = source_name or self.get_current_scene()
        data: dict[str, Any] = {
            "sourceName": src,
            "imageFormat": "png",
            "imageFilePath": str(out_path),
        }
        if width:
            data["imageWidth"] = int(width)
        if height:
            data["imageHeight"] = int(height)
        self.call("SaveSourceScreenshot", data)
        return out_path


def _connect_from_args(args: argparse.Namespace) -> OBSWebSocketClient:
    cfg = load_obs_ws_config()
    port = args.port or int(cfg.get("server_port", 4455))
    password = args.password if args.password is not None else str(cfg.get("server_password", ""))
    return OBSWebSocketClient(host=args.host, port=port, password=password, timeout=args.timeout)


def cmd_check(args: argparse.Namespace) -> int:
    cfg = load_obs_ws_config()
    print(f"OBS WebSocket config: enabled={cfg.get('server_enabled')} port={cfg.get('server_port')}")
    try:
        with _connect_from_args(args) as obs:
            ver = obs.call("GetVersion")
            scene = obs.get_current_scene()
            rec = obs.call("GetRecordStatus")
            print(
                f"CONNECTED OK | OBS {ver.get('obsVersion')} | WebSocket {ver.get('obsWebSocketVersion')} "
                f"| Scene='{scene}' | Recording={rec.get('outputActive')}"
            )
            return 0
    except OSError as exc:
        print(f"NOT RUNNING / UNREACHABLE: {exc}")
        print("Open OBS Studio first (WebSocket is enabled on port 4455) and re-run `check`.")
        return 1


def cmd_screenshot(args: argparse.Namespace) -> int:
    with _connect_from_args(args) as obs:
        saved = obs.save_screenshot(Path(args.out), source_name=args.source, width=args.width, height=args.height)
        print(f"Saved screenshot: {saved}")
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    with _connect_from_args(args) as obs:
        if args.action == "start":
            obs.call("StartRecord")
            print("OBS recording STARTED.")
        elif args.action == "stop":
            res = obs.call("StopRecord")
            print(f"OBS recording STOPPED. Output: {res.get('outputPath')}")
        elif args.action == "status":
            res = obs.call("GetRecordStatus")
            print(json.dumps(res, indent=2))
    return 0


def _read_turn_from_state(state_path: Path) -> int | None:
    if not state_path.exists():
        return None
    try:
        data = json.loads(state_path.read_text(encoding="utf-8", errors="ignore"))
        turn = data.get("turn")
        if turn is None and isinstance(data.get("campaign"), dict):
            turn = data["campaign"].get("turn")
        return int(turn) if turn is not None else None
    except Exception:
        return None


def cmd_watch_turns(args: argparse.Namespace) -> int:
    state_path = Path(args.state_file).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Watching {state_path} -> saving turn screenshots to {out_dir}")
    print("Press Ctrl+C to stop.")
    last_turn: int | None = None
    with _connect_from_args(args) as obs:
        scene = args.source or obs.get_current_scene()
        print(f"Connected to OBS (source='{scene}'). Waiting for turn updates...")
        try:
            while True:
                turn = _read_turn_from_state(state_path)
                if turn is not None and turn != last_turn:
                    if args.delay > 0:
                        time.sleep(args.delay)
                    shot_path = out_dir / f"turn_{turn:03d}.png"
                    obs.save_screenshot(shot_path, source_name=scene, width=args.width, height=args.height)
                    print(f"[Turn {turn:03d}] Captured {shot_path.name}")
                    last_turn = turn
                time.sleep(args.poll)
        except KeyboardInterrupt:
            print("\nStopped turn watcher.")
    return 0


def cmd_stitch(args: argparse.Namespace) -> int:
    in_dir = Path(args.in_dir).resolve()
    frames = sorted(in_dir.glob("turn_*.png"))
    if not frames:
        print(f"No turn_*.png files found in {in_dir}")
        return 1
    ffmpeg = args.ffmpeg or find_ffmpeg()
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Use ffmpeg concat demuxer so non-contiguous turn numbers (e.g. T9..T50) work seamlessly.
    list_file = in_dir / "_concat_frames.txt"
    frame_dur = 1.0 / float(args.fps)
    lines = []
    for f in frames:
        escaped = str(f).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
        lines.append(f"duration {frame_dur:.6f}")
    # Repeat last frame so concat demuxer holds it cleanly
    lines.append(f"file '{str(frames[-1]).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    try:
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-vf",
            "format=yuv420p",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-r",
            "30",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        subprocess.run(cmd, check=True)
        size_mb = out_path.stat().st_size / (1024 * 1024)
        print(f"Stitched {len(frames)} frames at {args.fps} fps -> {out_path} ({size_mb:.1f} MB)")
    finally:
        if list_file.exists():
            list_file.unlink()
    return 0


def cmd_summarize_run(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).resolve()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else run_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    snaps_dir = run_dir / "snapshots"
    snap_files = sorted(snaps_dir.glob("turn_*.json")) if snaps_dir.exists() else []
    snapshots: list[dict[str, Any]] = []
    for sf in snap_files:
        try:
            snapshots.append(json.loads(sf.read_text(encoding="utf-8")))
        except Exception:
            continue

    turn_logs: list[dict[str, Any]] = []
    log_path = run_dir / "turn_logs.jsonl"
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                turn_logs.append(json.loads(line))
            except Exception:
                continue

    # Deduplicate turn logs by (turn, faction_key) keeping the latest entry
    dedup_logs: dict[tuple[int, str], dict[str, Any]] = {}
    for entry in turn_logs:
        t = entry.get("turn")
        fk = entry.get("faction_key")
        if t is not None and fk:
            dedup_logs[(int(t), str(fk))] = entry

    # Build region/treasury timeline and detect turning points (region gains/losses)
    timeline: list[dict[str, Any]] = []
    prev_regions: dict[str, set[str]] = {}
    turning_points: list[str] = []
    faction_models: dict[str, str] = {}

    for (_, fk), entry in sorted(dedup_logs.items()):
        if fk not in faction_models and entry.get("model"):
            thinking = entry.get("thinking") or ""
            faction_models[fk] = f"{entry.get('agent', '')}/{entry.get('model')} ({thinking})".strip()

    for snap in snapshots:
        turn = snap.get("turn")
        watched = snap.get("watched") or {}
        if not watched:
            raw_facs = snap.get("factions")
            target_keys = set(faction_models.keys()) if faction_models else None
            if isinstance(raw_facs, dict):
                watched = {
                    fk: fdata for fk, fdata in raw_facs.items()
                    if target_keys is None or fk in target_keys
                }
            elif isinstance(raw_facs, list):
                for item in raw_facs:
                    if not isinstance(item, dict):
                        continue
                    fk = item.get("key") or item.get("faction_key")
                    if fk and (target_keys is None or fk in target_keys):
                        watched[str(fk)] = item
        row: dict[str, Any] = {"turn": turn, "factions": {}}
        for fk, fdata in watched.items():
            if not isinstance(fdata, dict):
                continue
            raw_regs = fdata.get("regions") or []
            reg_list = {
                r if isinstance(r, str) else str(r.get("key") or r.get("region_key"))
                for r in raw_regs
                if isinstance(r, (str, dict))
            }
            reg_count = fdata.get("regions_count", len(reg_list))
            row["factions"][fk] = {
                "regions_count": reg_count,
                "treasury": fdata.get("treasury"),
                "wars": len(fdata.get("at_war_with") or fdata.get("wars") or []),
            }
            if fk in prev_regions:
                gained = sorted(reg_list - prev_regions[fk])
                lost = sorted(prev_regions[fk] - reg_list)
                if gained:
                    turning_points.append(f"- **Turn {turn} — `{fk}` captured:** {', '.join(gained)} (now {reg_count} regions)")
                if lost:
                    turning_points.append(f"- **Turn {turn} — `{fk}` lost:** {', '.join(lost)} (now {reg_count} regions)")
            prev_regions[fk] = reg_list
        timeline.append(row)

    stats_path = out_dir / "match_stats.json"
    stats_payload = {
        "run_name": run_dir.name,
        "models": faction_models,
        "turns_recorded": len(timeline),
        "timeline": timeline,
    }
    stats_path.write_text(json.dumps(stats_payload, indent=2), encoding="utf-8")

    # Write MATCH_STORY.md for HyperFrames / video scripting
    md_lines = [
        f"# Match Story: `{run_dir.name}`",
        "",
        "## Factions & Models",
    ]
    if faction_models:
        for fk, m in faction_models.items():
            md_lines.append(f"- **`{fk}`**: `{m}`")
    else:
        md_lines.append("- *(No model metadata found in turn_logs.jsonl)*")

    if timeline:
        first_row, last_row = timeline[0], timeline[-1]
        md_lines += [
            "",
            f"## Outcome Summary (Turn {first_row['turn']} → Turn {last_row['turn']})",
        ]
        for fk in sorted(last_row["factions"].keys()):
            start_r = first_row["factions"].get(fk, {}).get("regions_count", "?")
            end_r = last_row["factions"].get(fk, {}).get("regions_count", "?")
            end_g = last_row["factions"].get(fk, {}).get("treasury", "?")
            md_lines.append(f"- **`{fk}`**: {start_r} → **{end_r} regions** (final treasury: {end_g})")

    md_lines += ["", "## Key Territory Swings (Captures & Losses)"]
    if turning_points:
        md_lines.extend(turning_points)
    else:
        md_lines.append("- *(No territory changes detected across snapshots)*")

    md_lines += ["", "## LLM Turn-by-Turn Reasoning (`thought_summary`)"]
    for (t, fk), entry in sorted(dedup_logs.items()):
        thought = (entry.get("thought_summary") or "").strip()
        if not thought:
            continue
        held = entry.get("held_seconds")
        held_str = f" ({held:.1f}s)" if isinstance(held, (int, float)) else ""
        md_lines.append(f"- **T{t} `{fk}`{held_str}:** {thought}")

    story_path = out_dir / "MATCH_STORY.md"
    story_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {story_path} ({len(turning_points)} territory events, {len(dedup_logs)} logged turns)")
    print(f"Wrote {stats_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="OBS WebSocket v5 auto-filming & match summary helper.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=0, help="Override OBS WebSocket port (default: from OBS config.json)")
    p.add_argument("--password", default=None, help="Override OBS WebSocket password")
    p.add_argument("--timeout", type=float, default=10.0)

    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="Test OBS WebSocket connection")

    ps = sub.add_parser("screenshot", help="Take one PNG screenshot via OBS")
    ps.add_argument("--out", required=True, help="Output PNG path")
    ps.add_argument("--source", default=None, help="OBS source/scene name (default: active scene)")
    ps.add_argument("--width", type=int, default=None)
    ps.add_argument("--height", type=int, default=None)

    pr = sub.add_parser("record", help="Control OBS recording")
    pr.add_argument("action", choices=["start", "stop", "status"])

    pw = sub.add_parser("watch-turns", help="Auto-snap turn_NNN.png whenever state_reader/state.json turn advances")
    pw.add_argument("--out-dir", required=True, help="Folder to save turn_NNN.png screenshots")
    pw.add_argument("--state-file", default=str(DEFAULT_STATE_FILE), help="Path to state_reader/state.json")
    pw.add_argument("--source", default=None, help="OBS source/scene name (default: active scene)")
    pw.add_argument("--delay", type=float, default=1.5, help="Seconds to wait after turn increments before snapping")
    pw.add_argument("--poll", type=float, default=1.0, help="Polling interval in seconds")
    pw.add_argument("--width", type=int, default=None)
    pw.add_argument("--height", type=int, default=None)

    pst = sub.add_parser("stitch", help="Stitch turn_*.png into an MP4 timelapse")
    pst.add_argument("--in-dir", required=True, help="Folder containing turn_*.png")
    pst.add_argument("--out", required=True, help="Output MP4 path")
    pst.add_argument("--fps", type=float, default=4.0, help="Turns per second in timelapse (default: 4)")
    pst.add_argument("--ffmpeg", default=None, help="Path to ffmpeg.exe")

    psum = sub.add_parser("summarize-run", help="Generate MATCH_STORY.md + match_stats.json from a live_test run")
    psum.add_argument("--run-dir", required=True, help="Path to campaign_data/live_test/runs/<label>")
    psum.add_argument("--out-dir", default=None, help="Output directory (default: inside run-dir)")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "check":
        return cmd_check(args)
    if args.cmd == "screenshot":
        return cmd_screenshot(args)
    if args.cmd == "record":
        return cmd_record(args)
    if args.cmd == "watch-turns":
        return cmd_watch_turns(args)
    if args.cmd == "stitch":
        return cmd_stitch(args)
    if args.cmd == "summarize-run":
        return cmd_summarize_run(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
