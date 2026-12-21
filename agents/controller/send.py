#!/usr/bin/env python3
"""Send a message to an agent pane, safely.

Usage: send.py [--force] [--wait SECONDS] TARGET MESSAGE
TARGET is "session" or "host/session" as shown on the dashboard (host may be its short name).
Refuses when the prompt box holds text the user typed (a dim suggestion is fine), unless --force.
"""
import argparse, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan import STATE, rex, input_box  # noqa: E402

PREFIX = "Relayed from the controller session on behalf of the user: "


def find(target):
    host, _, sess = target.rpartition("/")
    panes = json.load(open(os.path.join(STATE, "scan.json")))["panes"]
    hits = [p for p in panes if p["session"] == sess and p["claude"]
            and (not host or host in p["host"])]
    if len(hits) != 1:
        sys.exit(f"{target}: {len(hits)} matching agent panes in scan.json; run scan.py or add the host")
    return hits[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="send even if the user has a draft")
    ap.add_argument("--dry-run", action="store_true", help="run the checks, send nothing")
    ap.add_argument("--wait", type=int, default=15, help="seconds to wait before checking delivery")
    ap.add_argument("target")
    ap.add_argument("message")
    a = ap.parse_args()
    p = find(a.target)
    host = None if p["host"] == "local" else p["host"]
    ids = ["-s", p["session_id"], "-b", p["block_id"]]

    vt = rex(host, "capture", *ids, "--format=vt")
    if vt is None:
        sys.exit("capture failed: pane gone or host down")
    text, ghost = input_box("\n".join(vt.splitlines()[-40:]))
    if text and not ghost and not a.force:
        sys.exit(f"refused: the user's draft is in the prompt box: {text!r}")

    msg = PREFIX + a.message
    if a.dry_run:
        print(json.dumps({"target": a.target, "would_send": msg, "prompt_box": text, "suggestion": ghost}))
        return
    if rex(host, "send", "--submit", *ids, msg) is None:
        sys.exit("rex send failed")
    time.sleep(a.wait)
    screen = rex(host, "capture", *ids, "--trim", "--unwrap") or ""
    delivered = msg[:60] in screen.replace("\n", " ")
    working = "esc to interrupt" in "\n".join(screen.splitlines()[-6:])
    print(json.dumps({"target": a.target, "delivered": delivered, "working": working}))
    sys.exit(0 if delivered else 1)


if __name__ == "__main__":
    main()
