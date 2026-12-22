#!/usr/bin/env python3
"""Send a message to an agent.

Usage: send.py [--dry-run] [--keys [--force]] TARGET MESSAGE
TARGET is "session" or "host/session" as shown on the dashboard (host may be its short name).

Default: deliver to the agent's Claude Code inbox (SendMessage). A headless `claude -p` on the
agent's host sends it, so it works over ssh, never touches the prompt box, and needs no secret.
--keys: type into the pane with rex instead. Refuses when the user's draft is in the prompt box,
unless --force.
"""
import argparse, json, os, re, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan import STATE, rex, input_box  # noqa: E402

PREFIX = "Relayed from the controller session on behalf of the user: "
# A plain ssh command has no login PATH, so try the installer's path first.
CLAUDE = 'c="$HOME/.local/bin/claude"; [ -x "$c" ] || c=claude; cd /tmp && "$c" -p --allowedTools SendMessage'


def find(target):
    host, _, sess = target.rpartition("/")
    panes = json.load(open(os.path.join(STATE, "scan.json")))["panes"]
    hits = [p for p in panes if p["session"] == sess and p["claude"]
            and (not host or host in p["host"])]
    named = [p for p in hits if p.get("peer") and p.get("last")]
    if len(named) == 1:  # a session can hold a second, empty Claude pane
        return named[0]
    if len(named) > 1:
        sys.exit(f"{target}: several agents ({', '.join(p['peer'] for p in named)}); add more of the name")
    if len(hits) != 1:
        sys.exit(f"{target}: {len(hits)} matching agent panes in scan.json; run scan.py or add the host")
    return hits[0]


def via_inbox(host, peer, msg):
    prompt = f"Use SendMessage to send this exact text to the peer session named {peer!r}: {json.dumps(msg)}. Then print only the tool result."
    cmd = ["sh", "-c", CLAUDE] if not host else ["ssh", "-o", "BatchMode=yes", host, CLAUDE]
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=180)
    ok = bool(re.search(r'"success"\s*:\s*true', p.stdout))
    return ok, (p.stdout.strip().splitlines() or [p.stderr.strip()[-200:]])[-1][:200]


def via_keys(host, p, msg, force):
    ids = ["-s", p["session_id"], "-b", p["block_id"]]
    vt = rex(host, "capture", *ids, "--format=vt")
    if vt is None:
        sys.exit("capture failed: pane gone or host down")
    text, ghost = input_box("\n".join(vt.splitlines()[-40:]))
    if text and not ghost and not force:
        sys.exit(f"refused: the user's draft is in the prompt box: {text!r}")
    if rex(host, "send", "--submit", *ids, msg) is None:
        sys.exit("rex send failed")
    time.sleep(15)
    screen = rex(host, "capture", *ids, "--trim", "--unwrap") or ""
    return msg[:60] in screen.replace("\n", " "), "typed into the pane"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keys", action="store_true", help="type into the pane instead of the inbox")
    ap.add_argument("--force", action="store_true", help="with --keys: send even if the user has a draft")
    ap.add_argument("--dry-run", action="store_true", help="resolve the target, send nothing")
    ap.add_argument("target")
    ap.add_argument("message")
    a = ap.parse_args()
    p = find(a.target)
    host = None if p["host"] == "local" else p["host"]
    msg = PREFIX + a.message
    route = "keys" if a.keys or not p.get("peer") else "inbox"
    if a.dry_run:
        print(json.dumps({"target": a.target, "route": route, "peer": p.get("peer"), "would_send": msg}))
        return
    ok, detail = via_inbox(host, p["peer"], msg) if route == "inbox" else via_keys(host, p, msg, a.force)
    print(json.dumps({"target": a.target, "route": route, "delivered": ok, "detail": detail}))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
