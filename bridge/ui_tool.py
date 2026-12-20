"""Dev tool: dump or click Rome II UI components by id path through the bridge.

  python bridge/ui_tool.py dump [path] [--depth 2]
  python bridge/ui_tool.py click <path>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge.client import request  # noqa: E402


def show(node: dict, indent: int = 0, visible_only: bool = False) -> None:
    if visible_only and not node.get("visible"):
        return
    flags = "" if node.get("visible") else " (hidden)"
    text = f' "{node["text"]}"' if node.get("text") else ""
    print("  " * indent + f'{node.get("id")} [{node.get("state")}]{flags}{text} children={node.get("children")}')
    kids = node.get("kids", [])
    if isinstance(kids, dict):  # Lua tables without the array marker encode as {"1": ..}
        kids = [kids[k] for k in sorted(kids, key=int)]
    for kid in kids:
        show(kid, indent + 1, visible_only)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["dump", "click"])
    ap.add_argument("path", nargs="?", default="")
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--max", type=int, default=60)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--visible", action="store_true", help="skip hidden subtrees")
    a = ap.parse_args()
    if a.action == "dump":
        data = request("ui_dump", f"path={a.path};depth={a.depth};max={a.max}")
        if not data.get("ok"):
            print(json.dumps(data, indent=1)); return 1
        print(json.dumps(data["tree"], indent=1)) if a.json else show(data["tree"], 0, a.visible)
    else:
        print(json.dumps(request("ui_click", f"path={a.path}"), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
