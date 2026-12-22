#!/usr/bin/env python3
"""Render the controller dashboard from scan.json (facts) and notes.json (judgement).

Writes dashboard.html in the state dir (a local page that reloads itself every 60 s).
With --md, also prints a short Markdown update for the chat.
"""
import html, json, os, sys, time

STATE = os.environ.get("CONTROLLER_STATE", os.path.expanduser("~/.local/state/controller"))
PAGE = os.path.join(STATE, "dashboard.html")
BG, TEXT, ACCENT, MUTED, LINE = "#fdf3ec", "#4d3a33", "#e07a4f", "#8a746a", "#ead8cc"
FAIL, PASS = "#b8382e", "#5e8c55"  # check states: red reads as broken, green as ready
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
    agents, seen = [], set()
    # A Rex session can hold a second, empty Claude pane: show the busiest pane once per session.
    panes = sorted(scan["panes"], key=lambda p: (not p.get("last"), -(p.get("active_ts") or 0)))
    for p in panes:
        if not p["claude"] or p["session"] == "controller" or key(p) in seen:
            continue
        seen.add(key(p))
        n = notes.get(key(p), {})
        agents.append({**p, "key": key(p), "task": n.get("task") or p.get("recap") or "",
                       "progress": n.get("progress"), "attention": n.get("attention", [])})
    for g in agents:
        g["active"] = g.get("state") in ("working", "draft") or \
            scan.get("ts", 0) - (g.get("active_ts") or 0) < ACTIVE_SECS
    # An agent that is working again has moved on: its old asks are likely stale, so they sink and get marked.
    asks = sorted(((a.get("rank", 99) + 1000 * (g.get("state") == "working"), g["key"], {**a, "stale": g.get("state") == "working"})
                   for g in agents if g["active"] for a in g["attention"] if a.get("kind") != "info"), key=lambda x: x[0])
    return scan, agents, asks, load("reviews.json", {"error": "never fetched"})


def e(s):
    return html.escape(str(s))


def meter(pct, color, label):
    if pct is None:
        return f'<div class="meter none" title="{label}: unknown">–</div>'
    return (f'<div class="meter" title="{label}: {pct}%"><div style="width:{pct}%;background:{color}"></div>'
            f'<span>{pct}%</span></div>')


def pr_ref(url):
    """github.com/uber-code/go-code/pull/123 -> go-code #123; .../D123 -> D123."""
    parts = url.rstrip("/").split("/")
    if "pull" in parts:
        i = parts.index("pull")
        return f"{parts[i - 1]} #{parts[i + 1]}"
    return parts[-1]


def days_ago(day):
    try:
        d = (time.time() - time.mktime(time.strptime(day[:10], "%Y-%m-%d"))) / 86400
    except ValueError:
        return "?"
    return "today" if d < 1 else f"{d:.0f} d" if d < 14 else f"{d / 7:.0f} w"


def pr_section(items):
    if not items:
        return '<p class="muted">No open PRs.</p>'
    groups = [("Checks failing", [r for r in items if r.get("checks") == "failing"]),
              ("Ready for review", [r for r in items if r.get("checks") != "failing" and not r.get("draft")]),
              ("Drafts", [r for r in items if r.get("checks") != "failing" and r.get("draft")])]
    bar = "".join(f'<div style="flex:{len(g)};background:{c}" title="{n}: {len(g)}"></div>'
                  for (n, g), c in zip(groups, (FAIL, PASS, LINE)) if g)
    out = [f'<div class="stack">{bar}</div><div class="muted small" style="margin:6px 0 4px">'
           + " · ".join(f"{n} {len(g)}" for n, g in groups) + "</div>"]
    for name, group in groups:
        if not group:
            continue
        out.append(f'<div class="group g{groups.index((name, group))}">{name} <span class="muted">{len(group)}</span></div><table class="prs">')
        for r in sorted(group, key=lambda r: r.get("updated", ""), reverse=True):
            checks = r.get("checks") or "unknown"
            out.append(
                f'<tr><td class="dot"><i class="c-{e(checks)}" title="checks {e(checks)}"></i></td>'
                f'<td class="ref">{e(pr_ref(r["url"]))}</td>'
                f'<td class="title"><a href="{e(r["url"])}" title="{e(r.get("title"))}">{e(r.get("title") or r["url"])}</a></td>'
                f'<td class="r muted">{days_ago(r.get("updated", ""))}</td></tr>')
        out.append("</table>")
    return "".join(out)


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
        f'{e(a.get("kind"))}</span></td><td class="s">{e(k.split("/")[-1])}</td><td>{e(a["text"])}{' <span class="muted small">(agent is working again: may be stale)</span>' if a.get("stale") else ""}</td></tr>'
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
        reviews = pr_section(rv.get("items", []))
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
details{{margin-top:16px}}
.group{{font-weight:600;margin:18px 0 2px}} table.prs{{table-layout:fixed}}
table.prs td{{vertical-align:middle;padding:6px;border-bottom:1px solid {LINE}}} td.dot{{width:14px}} td.ref{{width:130px;color:{MUTED};font-size:13px;white-space:nowrap}}
td.title{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}} table.prs td.r{{width:56px}}
td.title a{{color:{TEXT};text-decoration:none}} td.title a:hover{{color:{ACCENT};text-decoration:underline}}
i[class^=c-]{{display:inline-block;width:9px;height:9px;border-radius:50%;background:{LINE};border:1px solid {MUTED}}}
i.c-failing{{background:{FAIL};border-color:{FAIL}}} i.c-passing{{background:{PASS};border-color:{PASS}}}
.group.g0{{color:{FAIL}}} .group.g1{{color:{PASS}}} summary{{cursor:pointer;color:{MUTED}}}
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
        out += [f"| {i} | {s.split('/')[-1]} | {a.get('kind')} | {a['text']}{' (agent working again, may be stale)' if a.get('stale') else ''} |"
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
