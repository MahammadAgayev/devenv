#!/usr/bin/env python3
"""Render the controller dashboard from scan.json (facts) and notes.json (judgement).

Writes dashboard.html in the state dir (a local page that reloads itself every 60 s).
With --md, also prints a short Markdown update for the chat.
"""
import html, json, os, sys, time

STATE = os.environ.get("CONTROLLER_STATE", os.path.expanduser("~/.local/state/controller"))
PAGE = os.path.join(STATE, "dashboard.html")
BG, TEXT, ACCENT, MUTED, LINE = "#fdf3ec", "#4d3a33", "#e07a4f", "#8a746a", "#ead8cc"
URGENT = ("blocker", "approval")
ACTIVE_SECS = 6 * 3600  # agents quiet longer than this go under "Older"
KIND_ORDER = {"blocker": 0, "approval": 1, "decision": 2, "review": 3, "info": 4}


def load(name, default):
    p = os.path.join(STATE, name)
    return json.load(open(p)) if os.path.exists(p) else default


def key(p):
    return f"{'local' if p['host'] == 'local' else p['host'].split('.')[0]}/{p['session']}"


def collect():
    scan, notes = load("scan.json", {"panes": [], "hosts": []}), load("notes.json", {})
    agents = []
    for p in scan["panes"]:
        if not p["claude"] or p["session"] == "controller":
            continue
        n = notes.get(key(p), {})
        agents.append({**p, "key": key(p), "task": n.get("task") or p.get("recap") or "",
                       "progress": n.get("progress"), "attention": n.get("attention", [])})
    for g in agents:
        g["active"] = g.get("state") in ("working", "draft") or \
            scan.get("ts", 0) - (g.get("active_ts") or 0) < ACTIVE_SECS
    asks = sorted(((a.get("rank", 99), g["key"], a) for g in agents if g["active"] for a in g["attention"]
                   if a.get("kind") != "info"), key=lambda x: x[0])
    return scan, agents, asks, load("reviews.json", {"error": "never fetched"})


def e(s):
    return html.escape(str(s))


def meter(pct, color, label):
    if pct is None:
        return f'<div class="meter none" title="{label}: unknown">–</div>'
    return (f'<div class="meter" title="{label}: {pct}%"><div style="width:{pct}%;background:{color}"></div>'
            f'<span>{pct}%</span></div>')


def render(scan, agents, asks, rv):
    age = int((time.time() - scan.get("ts", 0)) / 60)
    states = {s: sum(a.get("state") == s for a in agents if a["active"]) for s in ("working", "needs-you", "draft", "idle")}
    total = max(len(agents), 1)
    seg_color = {"working": ACCENT, "needs-you": TEXT, "draft": MUTED, "idle": LINE}
    stack = "".join(f'<div style="flex:{v};background:{seg_color[s]}" title="{s}: {v}"></div>'
                    for s, v in states.items() if v)
    legend = " · ".join(f'<b style="color:{seg_color[s] if s != "idle" else MUTED}">■</b> {s} {v}'
                        for s, v in states.items())
    ask_rows = "".join(
        f'<tr><td class="n">{i}</td><td><span class="tag {"urgent" if a.get("kind") in URGENT else a.get("kind")}">'
        f'{e(a.get("kind"))}</span></td><td class="s">{e(k.split("/")[-1])}</td><td>{e(a["text"])}</td></tr>'
        for i, (_, k, a) in enumerate(asks, 1)) or '<tr><td colspan="4" class="muted">Nothing needs you.</td></tr>'
    def ago(g):
        h = (scan.get("ts", 0) - (g.get("active_ts") or 0)) / 3600
        return "now" if g.get("state") == "working" else f"{h:.0f} h ago" if h < 48 else f"{h / 24:.0f} d ago"

    def asks_of(g):
        n = sum(a.get("kind") != "info" for a in g["attention"])
        return f' · {n} open ask{"s" * (n != 1)}' if n else ""

    def rows(group):
        order = sorted(group, key=lambda g: (g.get("state") != "working", -(g.get("active_ts") or 0)))
        return "".join(
        f'<tr class="{"changed" if g.get("changed") else ""}"><td class="s">{e(g["session"])}'
        f'<div class="muted small">{e(g["host"].split(".")[0])} · {ago(g)}{asks_of(g)}</div></td>'
        f'<td><span class="state {e(g.get("state"))}">{e(g.get("state"))}</span></td>'
        f'<td>{meter(g["progress"], ACCENT, "progress (estimate)")}</td>'
        f'<td>{meter(g.get("ctx_pct"), ACCENT if (g.get("ctx_pct") or 0) >= 90 else MUTED, "context used")}</td>'
        f'<td class="r">${g.get("cost", 0):.0f}</td><td>{e(g["task"])}</td></tr>' for g in order)

    head = ('<tr class="muted small"><td>session</td><td>state</td><td>progress</td><td>context</td>'
            '<td class="r">cost</td><td>task</td></tr>')
    active = [g for g in agents if g["active"]]
    old = [g for g in agents if not g["active"]]
    agent_rows = f"<table>{head}{rows(active)}</table>" if active else f'<p class="muted">No agent active in {ACTIVE_SECS // 3600} h.</p>'
    if old:
        agent_rows += (f'<details><summary>Older: {len(old)} agents quiet for more than {ACTIVE_SECS // 3600} h</summary>'
                       f'<table>{head}{rows(old)}</table></details>')
    if "error" in rv:
        reviews = f'<p class="urgent-text">My PRs unavailable: {e(rv["error"])}. This is not zero.</p>'
    else:
        items = rv.get("items", [])
        reviews = ("".join(f'<li><a href="{e(r["url"])}">{e(r.get("title") or r["url"])}</a> '
                           f'<span class="tag {"urgent" if r.get("checks") == "failing" else ""}">{"draft · " if r.get("draft") else ""}'
                           f'checks {e(r.get("checks") or "unknown")}</span> '
                           f'<span class="muted">{e(r.get("updated", ""))}</span></li>' for r in items)
                   or '<li class="muted">No open PRs.</li>')
        reviews = f"<ul>{reviews}</ul>"
    hosts = " · ".join(f'{e(h["host"].split(".")[0])} {"✓" if h["ok"] else "✗ down"}' for h in scan.get("hosts", []))
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="60">
<title>Controller · {len(asks)} asks</title><style>
body{{background:{BG};color:{TEXT};font-family:"Proxima Nova",-apple-system,Helvetica,sans-serif;
max-width:1100px;margin:32px auto;padding:0 24px;font-size:15px}}
h1{{font-size:22px;margin:0}} h2{{font-size:15px;text-transform:uppercase;letter-spacing:.06em;color:{MUTED};margin:32px 0 8px}}
.muted{{color:{MUTED}}} .small{{font-size:12px}} .r{{text-align:right}} .n{{color:{MUTED};width:24px}}
.kpis{{display:flex;gap:40px;margin:20px 0 8px}} .kpi b{{display:block;font-size:30px}} .kpi span{{color:{MUTED}}}
.stack{{display:flex;height:10px;border-radius:5px;overflow:hidden;gap:2px}}
table{{width:100%;border-collapse:collapse}} td{{padding:8px 6px;border-bottom:1px solid {LINE};vertical-align:top}}
td.s{{font-weight:600;white-space:nowrap}} tr.changed td:first-child{{box-shadow:inset 3px 0 {ACCENT}}}
.tag{{font-size:12px;padding:2px 8px;border-radius:10px;border:1px solid {MUTED};color:{MUTED};white-space:nowrap}}
.tag.urgent{{background:{ACCENT};border-color:{ACCENT};color:{BG}}} .tag.decision{{border-color:{TEXT};color:{TEXT}}}
.state{{font-size:13px;color:{MUTED}}} .state.working{{color:{ACCENT};font-weight:600}} .state.needs-you,.state.draft{{color:{TEXT}}}
.meter{{position:relative;width:140px;height:18px;background:{LINE};border-radius:4px}}
.meter div{{height:100%;border-radius:4px}} .meter span{{position:absolute;right:6px;top:0;font-size:12px;line-height:18px}}
details{{margin-top:16px}} summary{{cursor:pointer;color:{MUTED}}}
.meter.none{{background:none;color:{MUTED}}} .urgent-text{{color:{ACCENT}}} a{{color:{ACCENT}}}
</style></head><body>
<h1>Controller</h1><div class="muted">scan {age} min ago · {time.strftime('%H:%M')} · {hosts} · reloads every 60 s</div>
<div class="kpis"><div class="kpi"><b>{len(asks)}</b><span>asks for you</span></div>
<div class="kpi"><b>{states['working']}</b><span>working</span></div>
<div class="kpi"><b>{sum(g["active"] for g in agents)}</b><span>active agents</span></div>
<div class="kpi"><b>${sum(a.get('cost', 0) for a in agents):.0f}</b><span>session cost</span></div></div>
<div class="stack">{stack}</div><div class="muted small" style="margin-top:6px">{legend}</div>
<h2>Needs you, most urgent first</h2><table>{ask_rows}</table>
<h2>Active agents (last {ACTIVE_SECS // 3600} h)</h2><div class="muted small">Progress is the controller's estimate. Orange edge: changed since last scan. Asks of older agents stay with them under Older.</div>
{agent_rows}
<h2>My open PRs</h2>{reviews}
</body></html>"""


def markdown(agents, asks, rv, k=3):
    out = []
    if asks:
        out += ["| # | Session | Kind | Ask |", "|---|---|---|---|"]
        out += [f"| {i} | {s.split('/')[-1]} | {a.get('kind')} | {a['text']} |"
                for i, (_, s, a) in enumerate(asks[:k], 1)]
        if len(asks) > k:
            out.append(f"\n{len(asks) - k} more asks on the page.")
    working = [f"{g['session']} ({g['progress']}%)" if g["progress"] is not None else g["session"]
               for g in agents if g.get("state") == "working"]
    old = sum(not g["active"] for g in agents)
    full = [f"{g['session']} {g['ctx_pct']}%" for g in agents if g["active"] and (g.get("ctx_pct") or 0) >= 90]
    out.append("")
    out.append("Working: " + (", ".join(working) or "none") + ".")
    if full:
        out.append("Context nearly full: " + ", ".join(full) + ".")
    if old:
        out.append(f"{old} agents quiet for more than {ACTIVE_SECS // 3600} h are under Older on the page.")
    if "error" in rv:
        out.append(f"My PRs: unknown (`{rv['error']}`), not zero.")
    else:
        items = rv.get("items", [])
        failing = sum(r.get("checks") == "failing" for r in items)
        out.append(f"My open PRs: {len(items)}, {failing} with failing checks (list on the page).")
    out.append(f"Page: {PAGE}")
    return "\n".join(out)


def main():
    scan, agents, asks, rv = collect()
    with open(PAGE, "w") as f:
        f.write(render(scan, agents, asks, rv))
    if "--md" in sys.argv:
        print(markdown(agents, asks, rv))
    else:
        print(PAGE)


if __name__ == "__main__":
    main()
