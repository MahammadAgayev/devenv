#!/usr/bin/env python3
"""Scan every Rex pane on every host. Write state/scan.json and state/captures/*.txt."""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

# Host names and screens are private: keep both outside the repo.
STATE = os.environ.get("CONTROLLER_STATE", os.path.expanduser("~/.local/state/controller"))
CAPS = os.path.join(STATE, "captures")
HOSTS_FILE = os.path.expanduser("~/.config/controller/hosts")
# None = this machine. Any ssh to a snapshotted host wakes it, so list only live hosts in HOSTS_FILE.
HOSTS = [None] + ([l.strip() for l in open(HOSTS_FILE) if l.strip() and not l.startswith("#")]
                  if os.path.exists(HOSTS_FILE) else [])
TAIL = 120


def rex(host, *args, timeout=30):
    cmd = ["rex"] + (["-S", host] if host else []) + list(args)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.stdout if p.returncode == 0 else None
    except subprocess.TimeoutExpired:
        return None


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def input_box(vt):
    """Return (text, is_suggestion). Claude Code draws its prompt suggestion dim (SGR 2)."""
    for raw in reversed(vt.splitlines()[-15:]):
        if ANSI.sub("", raw).startswith("❯"):
            text = ANSI.sub("", raw)[1:].strip()
            return text, "\x1b[2m" in raw and bool(text)
    return "", False


def parse(screen, vt=""):
    """Pull agent facts from the Claude Code screen."""
    lines = screen.splitlines()
    tail = "\n".join(lines[-40:])
    info = {}
    if m := re.search(r"Tokens:(\S+) \[[^\]]*?(\d+)%", tail):
        info["ctx_pct"] = int(m.group(2))
    if m := re.search(r"session \$([\d.]+)", tail):
        info["cost"] = float(m.group(1))
    if m := re.search(r"([+-]\d+/-\d+) lines", tail):
        info["lines"] = m.group(1)
    recaps = [l for l in lines if l.lstrip().startswith("※ recap:")]
    if recaps:
        i = lines.index(recaps[-1])
        rec = [lines[i].split("recap:", 1)[1].strip()]
        for l in lines[i + 1:i + 4]:
            if not l.strip() or l.startswith("─") or "[-]" in l or "/pull/" in l:
                break
            rec.append(l.strip())
        info["recap"] = re.sub(r"\(turn off recaps.*?\)", "", " ".join(rec)).strip()
    prs = re.findall(r"^\s*[○●◐✓✗]\s+(\S+/pull/\d+)\s+(.+?)\s*$", tail, re.M)
    if prs:
        info["prs"] = [{"pr": p, "status": st} for p, st in prs]
    if m := re.findall(r"done (.+?)\s*$", tail, re.M):
        info["last_done"] = m[-1]
    text, ghost = input_box(vt)
    if text:
        info["suggestion" if ghost else "draft"] = text
    if re.search(r"esc to interrupt|\(\d+[ms] .*tokens|Running…", tail):
        info["state"] = "working"
    elif re.search(r"Do you want to|❯ 1\. Yes|Allow .*\?|\[y/n\]", tail):
        info["state"] = "needs-you"
    elif info.get("draft"):
        info["state"] = "draft"   # text typed, not sent
    else:
        info["state"] = "idle"
    q = [l.strip() for l in lines[-30:] if l.strip().endswith("?") and not l.startswith(("❯", "›"))]
    if q:
        info["question"] = q[-1]
    return info


def scan_block(host, sess, win, blk):
    b = blk["block_id"]
    proc = json.loads(rex(host, "block", "call", "-s", b, "-b", b, "process") or "{}")
    fg = proc.get("foreground") or {}
    screen = rex(host, "capture", "-s", b, "-b", b, "--trim", "--unwrap") or ""
    screen = "\n".join(screen.splitlines()[-TAIL:])
    # Some hosts start claude through a wrapper, so also detect the Claude Code UI on screen.
    is_claude = (fg.get("argv0") == "claude" or "/claude/" in fg.get("path", "")
                 or "shift+tab to cycle" in screen or "⏵⏵" in screen)
    rec = {
        "host": host or "local", "session": sess["label"], "session_id": sess["session_id"],
        "window": win.get("label"), "block_id": b, "program": fg.get("argv0") or fg.get("name"),
        "cwd": fg.get("cwd"), "claude": is_claude,
    }
    if is_claude:
        vt = rex(host, "capture", "-s", b, "-b", b, "--format=vt") or ""
        rec.update(parse(screen, "\n".join(vt.splitlines()[-40:])))
    name = f"{rec['host']}__{sess['label']}__{b[-8:]}.txt".replace("/", "_")
    with open(os.path.join(CAPS, name), "w") as f:
        f.write(screen)
    rec["capture"] = os.path.join(CAPS, name)
    return rec


def scan_host(host):
    out = rex(host, "ls", "--json", timeout=45)
    if not out:
        return {"host": host or "local", "ok": False, "detail": "rex ls failed or timed out"}, []
    jobs = []
    for s in json.loads(out)["sessions"]:
        ins = json.loads(rex(host, "session", "inspect", s["session_id"], "--json") or "{}")
        for w in ins.get("windows", []):
            for layer in w.get("layers", []):
                for blk in layer.get("blocks", []):
                    jobs.append((host, s, w, blk))
    with ThreadPoolExecutor(8) as ex:
        recs = list(ex.map(lambda j: scan_block(*j), jobs))
    peers = claude_peers(host)
    for r in recs:
        r.update(peers.get(r["block_id"], {}))
        if r.get("status") == "busy":
            r["state"] = "working"
    return {"host": host or "local", "ok": True}, recs


def claude_peers(host):
    """Claude Code's session registry on HOST, keyed by Rex block id (see peers.py). {} on failure."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "peers.py")
    cmd = ["python3", script] if not host else ["ssh", "-o", "BatchMode=yes", host, "python3", "-"]
    try:
        with open(script) as f:
            p = subprocess.run(cmd, stdin=f if host else None, capture_output=True, text=True, timeout=45)
        return json.loads(p.stdout) if p.returncode == 0 else {}
    except (subprocess.TimeoutExpired, ValueError):
        return {}


def reviews():
    """My open PRs (authored by me, open or draft). On failure keep the error, so the dashboard never shows a false 0.

    gh cannot do this: the uber-code org blocks the gh app (403) and its search returns 502.
    code-mcp's inbox covers GitHub PRs and Phabricator diffs.
    """
    args = {"user_name": "@me", "inbox_view": "authored_by_me", "page_size": 50, "page_number": 1}
    try:
        p = subprocess.run(["aifx", "mcp", "call", "code-mcp", "get_user_inbox", "--args", json.dumps(args)],
                           capture_output=True, text=True, timeout=60, cwd=os.path.expanduser("~"))
    except (subprocess.TimeoutExpired, FileNotFoundError) as err:
        return {"error": f"code-mcp inbox: {err}"[:120]}
    if p.returncode:
        msg = (p.stdout.strip() or p.stderr.strip() or "aifx failed").splitlines()[-1]
        return {"error": f"code-mcp inbox: {msg}"[:120]}
    try:
        d = json.loads(p.stdout)
    except ValueError:
        return {"error": "code-mcp inbox: reply is not JSON"}
    return {"query": d.get("query", ""), "items": [
        {"url": i["url"], "title": i["title"], "author": i.get("author_username", ""),
         "updated": i.get("updated_at", "")[:10],
         "draft": i.get("source_status", "").endswith("_DRAFT"),
         "checks": i.get("checks_status", "").replace("CHECK_STATUS_", "").lower()} for i in d.get("review_items", [])]}


def done_ts(text, now):
    """Turn Claude's "done 3:39 PM" / "Thursday 2:21 PM" into a timestamp. Unknown: now."""
    import datetime as dt
    m = re.match(r"(?:(\w+day) )?(\d{1,2}:\d\d [AP]M)$", (text or "").strip())
    if not m:
        return now
    today = dt.datetime.fromtimestamp(now)
    t = dt.datetime.strptime(m[2], "%I:%M %p").time()
    day = today.date()
    if not m[1] and t > today.time():
        day -= dt.timedelta(days=1)  # a time later than now was yesterday
    if m[1]:
        days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        back = (today.weekday() - days.index(m[1].lower())) % 7 or 7
        day -= dt.timedelta(days=back)
    return dt.datetime.combine(day, t).timestamp()


def main():
    os.makedirs(CAPS, exist_ok=True)
    with ThreadPoolExecutor(len(HOSTS)) as ex:
        results = list(ex.map(scan_host, HOSTS))
    data = {"ts": time.time(), "hosts": [r[0] for r in results],
            "panes": [p for r in results for p in r[1]]}
    # Screens differ every scan (timers in the status line), so compare parsed facts instead.
    old_path = os.path.join(STATE, "scan.json")
    old = {p["block_id"]: p for p in json.load(open(old_path))["panes"]} if os.path.exists(old_path) else {}
    facts = ("state", "last_done", "cost", "question", "recap", "prs", "last")
    for p in data["panes"]:
        o = old.get(p["block_id"])
        if p.get("program") is None and o:  # cannot read the pane now: keep the last good facts
            p.update({**o, "changed": False, "read_failed": True})
            continue
        p["changed"] = o is None or any(o.get(f) != p.get(f) for f in facts)
        # Last time we saw the agent act or the user type; page.py hides quiet agents (ACTIVE_SECS).
        if p.get("last_ts"):  # exact time of the agent's last message, from its session log
            import datetime as dt
            ts = dt.datetime.fromisoformat(p["last_ts"].replace("Z", "+00:00")).timestamp()
            p["active_ts"] = data["ts"] if p.get("state") in ("working", "draft") else ts
        elif p["changed"] or p.get("state") in ("working", "draft"):
            p["active_ts"] = data["ts"] if o else done_ts(p.get("last_done"), data["ts"])
        else:
            p["active_ts"] = o.get("active_ts") or done_ts(p.get("last_done"), data["ts"])
    with open(os.path.join(STATE, "reviews.json"), "w") as f:
        json.dump(reviews(), f, indent=1)
    with open(os.path.join(STATE, "scan.json"), "w") as f:
        json.dump(data, f, indent=1)
    print(f"{len(data['panes'])} panes, {sum(p['claude'] for p in data['panes'])} claude")


if __name__ == "__main__":
    main()
