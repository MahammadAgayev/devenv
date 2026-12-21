#!/usr/bin/env python3
"""Print an ASCII dashboard from scan.json (facts) and notes.json (controller's judgement)."""
import json, os, sys, time

STATE = os.environ.get("CONTROLLER_STATE", os.path.expanduser("~/.local/state/controller"))
C = {"r": "\033[0m", "b": "\033[1m", "dim": "\033[2m", "red": "\033[31m", "grn": "\033[32m",
     "yel": "\033[33m", "cyn": "\033[36m"} if sys.stdout.isatty() or "--color" in sys.argv else {}
c = lambda k, s: f"{C.get(k, '')}{s}{C.get('r', '')}"
ICON = {"working": ("grn", "▶ work"), "needs-you": ("red", "! you "), "draft": ("yel", "✎ draft"),
        "idle": ("dim", "· idle")}
KIND = {"decision": "yel", "blocker": "red", "approval": "red", "review": "cyn", "info": "dim"}


def load(name, default):
    p = os.path.join(STATE, name)
    return json.load(open(p)) if os.path.exists(p) else default


def bar(pct, width=10):
    if pct is None:
        return " " * width + "    "
    full = round(pct / 100 * width)
    return "█" * full + "░" * (width - full) + f" {pct:>3}%"


def key(p):
    return f"{'local' if p['host'] == 'local' else p['host'].split('.')[0]}/{p['session']}"


def head(k=3):
    """Attention head: only what needs the user now. Top-k ranked asks, who is working, one risk line."""
    scan, notes = load("scan.json", {"panes": []}), load("notes.json", {})
    agents = [p for p in scan["panes"] if p["claude"] and p["session"] != "controller"]
    name = lambda p: p["session"]
    asks = sorted(((a.get("rank", 9), name(p), a) for p in agents
                   for a in notes.get(key(p), {}).get("attention", []) if a.get("kind") != "info"),
                  key=lambda x: x[0])
    working = [p for p in agents if p.get("state") == "working"]
    age = int((time.time() - scan.get("ts", 0)) / 60)
    print(f"{len(working)} working · {len({n for _, n, _ in asks})} waiting on you · "
          f"{len(asks)} asks" + c("dim", f"   scan {age}m ago"))
    for i, (_, n, a) in enumerate(asks[:k], 1):
        mark = "▲" if a.get("kind") in ("blocker", "approval") else "◆"
        print(f" {i} {c(KIND.get(a.get('kind'), 'dim'), mark)} {n:<20} {a['text'][:90] + ('…' if len(a['text']) > 90 else '')}")
    if len(asks) > k:
        print(c("dim", f"   +{len(asks) - k} more: dash.py --full"))
    for p in working:
        n = notes.get(key(p), {})
        print(f" {c('grn', '▶')} {name(p):<20} {bar(n.get('progress'))}  {n.get('task', '')[:50]}")
    full = [f"{name(p)} {p['ctx_pct']}%" for p in agents if (p.get("ctx_pct") or 0) >= 90]
    if full:
        print(f" {c('red', '⚠')} context nearly full: " + ", ".join(full))
    changed = [name(p) for p in agents if p.get("changed")]
    if changed:
        print(f" {c('cyn', 'Δ')} changed since last scan: " + ", ".join(changed))


def main():
    if "--full" not in sys.argv:
        k = int(sys.argv[sys.argv.index("--k") + 1]) if "--k" in sys.argv else 3
        return head(k)
    scan, notes = load("scan.json", {"panes": [], "hosts": []}), load("notes.json", {})
    agents = [p for p in scan["panes"] if p["claude"] and p["session"] != "controller"]
    age = int((time.time() - scan.get("ts", 0)) / 60)
    hosts = "  ".join(f"{h['host'].split('.')[0]} {c('grn', '✓') if h['ok'] else c('red', '✗')}"
                      for h in scan["hosts"])
    count = {s: sum(p.get("state") == s for p in agents) for s in ICON}
    you = sum(1 for p in agents if notes.get(key(p), {}).get("attention")) or count["needs-you"]
    print(c("b", f"CONTROLLER  {time.strftime('%H:%M')}") + c("dim", f"  scan {age}m ago   ") + hosts)
    print(f"{len(agents)} agents: {count['working']} working · {you} need you · "
          f"{count['draft']} draft · {count['idle']} idle   " +
          f"cost ${sum(p.get('cost', 0) for p in agents):.0f}")
    print(c("dim", "─" * 96))
    print(c("dim", f"{'SESSION':<26}{'STATE':<9}{'PROGRESS (est)':<17}{'CONTEXT':<17}{'$':>5}  TASK"))
    for p in sorted(agents, key=lambda p: (-len(notes.get(key(p), {}).get("attention", [])), key(p))):
        n = notes.get(key(p), {})
        col, label = ICON.get(p.get("state"), ("dim", "?"))
        ctx = p.get("ctx_pct")
        ctxbar = c("red" if (ctx or 0) >= 90 else "dim", f"{bar(ctx):<17}")
        task = (n.get("task") or p.get("recap") or "")[:40]
        print(f"{key(p)[:25]:<26}{c(col, f'{label:<9}')}{bar(n.get('progress')):<17}{ctxbar}"
              f"{p.get('cost', 0):>5.0f}  {task}")
    items = [(a.get("rank", 9), key(p), a) for p in agents for a in notes.get(key(p), {}).get("attention", [])]
    if items:
        print(c("dim", "─" * 96))
        print(c("b", "NEEDS YOU"))
        for i, (_, k, a) in enumerate(sorted(items, key=lambda x: x[0]), 1):
            kind = a.get("kind", "info")
            print(f" {i:>2}. {c(KIND.get(kind, 'dim'), f'[{kind}]'):<20} {c('b', k.split('/')[-1])}: {a['text']}")
    prs = [(key(p), pr) for p in agents for pr in p.get("prs", [])]
    rv = load("reviews.json", {"error": "never fetched"})
    reviews = rv.get("items", [])
    if prs or rv:
        print(c("dim", "─" * 96))
        print(c("b", "PRs") + c("dim", "  (agents' own PRs, then PRs waiting for your review)"))
        for k, pr in [x for x in prs if x[1]["status"] not in ("closed", "merged")]:
            st = pr["status"]
            col = "red" if "fail" in st else "grn" if "ready" in st else "dim"
            print(f"   {k.split('/')[-1]:<22}{pr['pr']:<24}{c(col, st)}")
        for r in reviews:
            print(f"   {'review ' + r['author']:<22}{r['url']:<24}{r.get('title', '')[:50]}")
        if "error" in rv:
            print(c("red", f"   review requests: unavailable ({rv['error']})"))


if __name__ == "__main__":
    main()
