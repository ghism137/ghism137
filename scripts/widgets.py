#!/usr/bin/env python3
"""
Contribution widgets for the profile README — each one is an animated SVG
(light + dark) built from the real GitHub contribution calendar.

    ticker   $GHISM candlestick chart (price = EMA of daily contributions)
    stars    active days as stars, joined by a minimum spanning tree (Prim order)

Usage:
    python widgets.py --user ghism137 --out dist            # needs GITHUB_TOKEN
    python widgets.py --from-svg duck.svg --out dist        # preview from a duck SVG
"""
import argparse
import datetime as dt
import json
import math
import os
import random
import re
import urllib.request

LEVEL_MAP = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
             "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

THEME = {
    "light": dict(bg="#fbfaf6", panel="#ffffff", line="#d8d4c7", fg="#1f2328", mute="#6e7781",
                  acc="#0a7c42", amb="#b35c00", red="#c2410c",
                  levels=["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
                  sky="#f3f1ea", star="#0a7c42", edge="#b9b29c"),
    "dark": dict(bg="#0b0f0c", panel="#0f1512", line="#1f2a24", fg="#d7e3dc", mute="#6b7d73",
                 acc="#39d98a", amb="#ffb347", red="#ff6b6b",
                 levels=["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
                 sky="#070b14", star="#e8f1ff", edge="#2a3b5c"),
}

# ───────────────────────── data ─────────────────────────
CAL = "contributionCalendar{weeks{contributionDays{date contributionCount contributionLevel weekday}}}"
REPOS = ("commitContributionsByRepository(maxRepositories:100){repository{nameWithOwner} "
         "contributions(first:100){nodes{occurredAt commitCount}}}")
Q_LAST = "query($u:String!){user(login:$u){contributionsCollection{contributionYears %s %s}}}" % (CAL, REPOS)
Q_YEAR = ("query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){"
          "contributionsCollection(from:$f,to:$t){%s %s}}}" % (CAL, REPOS))

Q_STATS = """query($u:String!){user(login:$u){
  followers{totalCount}
  contributionsCollection{totalCommitContributions totalPullRequestContributions totalIssueContributions
    totalPullRequestReviewContributions totalRepositoriesWithContributedCommits restrictedContributionsCount}
  repositories(ownerAffiliations:OWNER,isFork:false,first:100,privacy:PUBLIC){totalCount nodes{stargazerCount
    languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}}}"""

STATS = {}          # filled by fetch(); empty in preview mode
REPOS_BY_DAY = {}   # date -> {repo: commits}   (empty in preview mode)
DAILY = {}          # date -> contributions, all time


def _gql(token, query, **var):
    body = json.dumps({"query": query, "variables": var}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body,
                                 headers={"Authorization": f"bearer {token}"})
    with urllib.request.urlopen(req) as r:
        return json.load(r)["data"]["user"]["contributionsCollection"]


def _absorb(cc):
    for repo in cc["commitContributionsByRepository"]:
        name = repo["repository"]["nameWithOwner"]
        for n in repo["contributions"]["nodes"]:
            d = dt.date.fromisoformat(n["occurredAt"][:10])
            REPOS_BY_DAY.setdefault(d, {})[name] = n["commitCount"]
    today = dt.date.today()
    for w in cc["contributionCalendar"]["weeks"]:
        for d in w["contributionDays"]:
            day = dt.date.fromisoformat(d["date"])
            if day <= today:  # the per-year calendar runs to Dec 31; drop future days
                DAILY[day] = d["contributionCount"]


def fetch(user, token):
    cc = _gql(token, Q_LAST, u=user)
    for y in cc["contributionYears"]:
        _absorb(_gql(token, Q_YEAR, u=user, f=f"{y}-01-01T00:00:00Z", t=f"{y}-12-31T23:59:59Z"))
    _absorb(cc)
    body = json.dumps({"query": Q_STATS, "variables": {"u": user}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body,
                                 headers={"Authorization": f"bearer {token}"})
    with urllib.request.urlopen(req) as r:
        STATS.update(json.load(r)["data"]["user"])
    grid = []
    for w in cc["contributionCalendar"]["weeks"]:
        col = [None] * 7
        for d in w["contributionDays"]:
            col[d["weekday"]] = (d["contributionCount"], LEVEL_MAP[d["contributionLevel"]],
                                 dt.date.fromisoformat(d["date"]))
        grid.append(col)
    return grid


def from_duck_svg(path, today):
    """Preview only: rebuild the grid from a duck.svg (levels known, counts approximated)."""
    svg = open(path, encoding="utf-8").read()
    light = THEME["light"]["levels"]
    cells = {}
    for x, y, fill in re.findall(r'<rect[^>]*x="(\d+)" y="(\d+)"[^>]*fill="(#[0-9a-f]+)"', svg):
        c, r = (int(x) - 18) // 14, (int(y) - 18) // 14
        cells[(c, r)] = light.index(fill) if fill in light else 0
    ncol = max(c for c, _ in cells) + 1
    last_sun = today - dt.timedelta(days=(today.weekday() + 1) % 7)
    approx = [0, 1, 3, 6, 10]
    grid = []
    for c in range(ncol):
        col = []
        for r in range(7):
            if (c, r) in cells:
                d = last_sun - dt.timedelta(days=7 * (ncol - 1 - c)) + dt.timedelta(days=r)
                col.append((approx[cells[(c, r)]], cells[(c, r)], d))
            else:
                col.append(None)
        grid.append(col)
    for col in grid:
        for v in col:
            if v:
                DAILY[v[2]] = v[0]
    return grid


def days(grid):
    return [(c, r, *v) for c, col in enumerate(grid) for r, v in enumerate(col) if v]


def svg_open(w, h, t, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<style>text{{font-family:{MONO};fill:{t["mute"]}}}{css}</style>'
            f'<rect width="{w}" height="{h}" rx="12" fill="{t["bg"]}" stroke="{t["line"]}"/>')


# ───────────────────────── 1. $GHISM ticker ─────────────────────────
ALPHA = 0.3
FRAMES = [("1W", 7, "day"), ("1M", 30, "day"), ("1Y", 364, "week")]


def _price_path():
    """Daily series from first to last known day, zeros filled; P_t = a*c_t + (1-a)*P_{t-1}."""
    d0, d1 = min(DAILY), max(DAILY)
    out, p, d = [], 0.0, d0
    while d <= d1:
        c = DAILY.get(d, 0)
        p = ALPHA * c + (1 - ALPHA) * p
        out.append((d, c, p))
        d += dt.timedelta(days=1)
    return out


def _bucket(d, unit):
    if unit == "day":
        return d
    if unit == "week":
        return d - dt.timedelta(days=(d.weekday() + 1) % 7)
    return d.replace(day=1)


def _candles(path, span, unit):
    if span is None:  # ALL: skip the empty years before the first contribution
        first = next((i for i, (_, c, _) in enumerate(path) if c > 0), 0)
        idx0 = max(0, first - first % 30)
    else:
        idx0 = max(0, len(path) - span)
    prev = path[idx0 - 1][2] if idx0 > 0 else 0.0
    groups = {}
    for d, c, p in path[idx0:]:
        groups.setdefault(_bucket(d, unit), []).append((d, c, p))
    out = []
    for k in sorted(groups):
        g = groups[k]
        ps = [p for *_, p in g]
        repos = set().union(*(REPOS_BY_DAY.get(d, {}).keys() for d, *_ in g))
        out.append(dict(d=k, o=prev, c=ps[-1], h=max([prev] + ps), l=min([prev] + ps),
                        n=sum(c for _, c, _ in g), repos=sorted(repos),
                        v=len(repos) if REPOS_BY_DAY else sum(c for _, c, _ in g)))
        prev = ps[-1]
    return out


def _xlabel(cd, i, n, unit, prev):
    d = cd["d"]
    if unit == "day":
        if n <= 7:
            return d.strftime("%a")
        return d.strftime("%b %d") if i % 5 == 0 else None
    if unit == "week":
        return d.strftime("%b") if prev and d.month != prev["d"].month else None
    if n > 24:
        return str(d.year) if d.month == 1 or i == 0 else None
    return d.strftime("%b %y") if i % 2 == 0 else None


def _panel(candles, unit, t, X0, X1, Y0, Y1, VOL, H):
    n = len(candles)
    hi = max(c["h"] for c in candles) or 1
    vmax = max(c["v"] for c in candles) or 1
    bw = (X1 - X0) / n
    y = lambda p: Y1 - (Y1 - Y0) * p / hi
    g = []
    for i in range(5):
        gy = Y0 + (Y1 - Y0) * i / 4
        g.append(f'<line x1="{X0}" x2="{X1}" y1="{gy:.1f}" y2="{gy:.1f}" stroke="{t["line"]}" stroke-dasharray="2 4"/>'
                 f'<text x="{X0 - 8}" y="{gy + 4:.1f}" font-size="10" text-anchor="end">{hi * (1 - i / 4):.1f}</text>')
    for i, cd in enumerate(candles):
        cx = X0 + bw * (i + .5)
        col = t["acc"] if cd["c"] >= cd["o"] else t["red"]
        top, bot = y(max(cd["o"], cd["c"])), y(min(cd["o"], cd["c"]))
        bwid = max(min(bw * .64, 28), 1.5)
        vh = VOL * cd["v"] / vmax
        tip = (f'{cd["d"]} · close {cd["c"]:.2f} · {cd["n"]} contributions · '
               f'{len(cd["repos"])} repo(s): {", ".join(r.split("/")[-1] for r in cd["repos"]) or "—"}')
        g.append(f'<g><line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y(cd["h"]):.1f}" y2="{y(cd["l"]):.1f}" stroke="{col}"/>'
                 f'<rect x="{cx - bwid / 2:.1f}" y="{top:.1f}" width="{bwid:.1f}" height="{max(bot - top, 1.2):.1f}" fill="{col}"/>'
                 f'<rect x="{cx - bwid / 2:.1f}" y="{H - 26 - vh:.1f}" width="{bwid:.1f}" height="{vh:.1f}" fill="{col}" opacity=".35"/>'
                 f'<title>{tip}</title></g>')
        lab = _xlabel(cd, i, n, unit, candles[i - 1] if i else None)
        if lab:
            g.append(f'<text x="{cx:.1f}" y="{Y1 + 14}" font-size="10" text-anchor="middle">{lab}</text>')
    if n > 1:
        ma = [sum(c["c"] for c in candles[max(0, i - 3):i + 1]) / len(candles[max(0, i - 3):i + 1]) for i in range(n)]
        pts = " ".join(f"{X0 + bw * (i + .5):.1f},{y(m):.1f}" for i, m in enumerate(ma))
        g.append(f'<polyline points="{pts}" fill="none" stroke="{t["amb"]}" stroke-width="1.6"/>')
    return "".join(g), hi


def ticker(grid, t, slot=6.0):
    W, H = 900, 310
    X0, X1, Y0, Y1, VOL = 56, W - 24, 78, 222, 40
    path = _price_path()
    T = slot * len(FRAMES)
    css = ["text{dominant-baseline:auto}"]
    out = []
    tabs_x = W - 24 - 46 * len(FRAMES)
    for k, (name, span, unit) in enumerate(FRAMES):
        cds = _candles(path, span, unit)
        body, hi = _panel(cds, unit, t, X0, X1, Y0, Y1, VOL, H)
        last, before = cds[-1]["c"], (cds[-2]["c"] if len(cds) > 1 else 0)
        chg = last - before
        sign, colr = ("▲", t["acc"]) if chg >= 0 else ("▼", t["red"])
        total = sum(c["n"] for c in cds)
        nrep = len(set().union(*(set(c["repos"]) for c in cds)))
        per = {"day": "1D", "week": "1W", "month": "1M"}[unit]
        a, b = 100 * k / len(FRAMES), 100 * (k + 1) / len(FRAMES)
        css.append(f"@keyframes f{k}{{0%{{opacity:0}}{a:.2f}%{{opacity:0}}{a + .5:.2f}%{{opacity:1}}"
                   f"{b - .5:.2f}%{{opacity:1}}{b:.2f}%,100%{{opacity:0}}}}"
                   f".f{k}{{opacity:0;animation:f{k} {T:.1f}s linear infinite}}")
        if k == 0:
            css[-1] = css[-1].replace("0%{opacity:0}0.00%{opacity:0}", "0%{opacity:1}")
        hdr = (f'<text x="124" y="34" font-size="20" font-weight="700" style="fill:{t["fg"]}">{last:.2f}</text>'
               f'<text x="196" y="34" font-size="14" style="fill:{colr}">{sign} {abs(chg):.2f}</text>'
               f'<text x="24" y="56" font-size="11">{name} · {per} candles · {total} contributions'
               + (f' · {nrep} repos' if REPOS_BY_DAY else '') + f' · HI {hi:.2f}</text>')
        tab = (f'<rect x="{tabs_x + 46 * k:.0f}" y="18" width="40" height="22" rx="5" fill="{t["acc"]}"/>'
               f'<text x="{tabs_x + 46 * k + 20:.0f}" y="33" font-size="11" text-anchor="middle" '
               f'style="fill:{t["bg"]};font-weight:700">{name}</text>')
        out.append(f'<g class="f{k}">{tab}{hdr}{body}</g>')
    tabs = "".join(f'<rect x="{tabs_x + 46 * k:.0f}" y="18" width="40" height="22" rx="5" fill="none" stroke="{t["line"]}"/>'
                   f'<text x="{tabs_x + 46 * k + 20:.0f}" y="33" font-size="11" text-anchor="middle">{nm}</text>'
                   for k, (nm, *_) in enumerate(FRAMES))
    head = (f'<text x="24" y="34" font-size="20" font-weight="700" style="fill:{t["fg"]}">$GHISM</text>'
            f'<text x="24" y="{H - 8}" font-size="10">price = EMA(α={ALPHA}) of daily contributions · '
            f'<tspan style="fill:{t["acc"]}">green</tspan> = activity rising over the candle · '
            f'<tspan style="fill:{t["amb"]}">— MA(4)</tspan> · bars = '
            + ("repos committed to" if REPOS_BY_DAY else "contributions") + '</text>')
    return svg_open(W, H, t, "".join(css)) + tabs + head + "".join(out) + "</svg>"


# ───────────────────────── 2. MST constellation ─────────────────────────
def stars(grid, t):
    """One star per active day at (week, weekday), joined by the MST (drawn in Prim order).
    Bottom strip: commits per repository over the same year."""
    W, H = 900, 300
    rnd = random.Random(137)
    act = [d for d in days(grid) if d[2] > 0]
    ncol = len(grid)
    SKY_B = 214
    pts = [(40 + (W - 80) * (c + rnd.uniform(-.35, .35)) / max(ncol - 1, 1),
            50 + (SKY_B - 70) * (r + rnd.uniform(-.4, .4)) / 6, lvl, cnt, date)
           for c, r, cnt, lvl, date in act]
    n = len(pts)
    inT, best, par, order = [False] * n, [math.inf] * n, [-1] * n, []
    best[0], total = 0, 0.0
    for _ in range(n):
        u = min((i for i in range(n) if not inT[i]), key=lambda i: best[i])
        inT[u] = True
        if par[u] >= 0:
            order.append((par[u], u)); total += best[u]
        for v in range(n):
            if not inT[v]:
                dd = math.dist(pts[u][:2], pts[v][:2])
                if dd < best[v]:
                    best[v], par[v] = dd, u
    step = 0.09
    css = ("@keyframes tw{50%{opacity:.35}}.s{animation:tw 3s ease-in-out infinite}"
           "@keyframes dr{to{stroke-dashoffset:0}}.e{animation:dr .5s ease forwards}"
           "@keyframes gr{from{transform:scaleX(0)}to{transform:scaleX(1)}}"
           ".bar{transform-box:fill-box;transform-origin:left;animation:gr 1s ease-out both}")
    out = [svg_open(W, H, t, css), f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="{t["sky"]}"/>']
    rs = random.Random(7)
    for _ in range(120):
        out.append(f'<circle cx="{rs.uniform(0, W):.0f}" cy="{rs.uniform(36, SKY_B):.0f}" r=".6" fill="{t["mute"]}" opacity=".5"/>')
    for i, (a_, b_) in enumerate(order):
        L = math.dist(pts[a_][:2], pts[b_][:2])
        out.append(f'<line class="e" x1="{pts[a_][0]:.1f}" y1="{pts[a_][1]:.1f}" x2="{pts[b_][0]:.1f}" y2="{pts[b_][1]:.1f}" '
                   f'stroke="{t["edge"]}" stroke-width="1.2" stroke-dasharray="{L:.1f}" stroke-dashoffset="{L:.1f}" '
                   f'style="animation-delay:{i * step:.2f}s"/>')
    deg = [0] * n
    for a_, b_ in order:
        deg[a_] += 1; deg[b_] += 1
    hub = deg.index(max(deg)) if n else 0
    for i, (x, yv, lvl, cnt, date) in enumerate(pts):
        r = 1.4 + lvl * 0.9 + (2.5 if i == hub else 0)
        repos = REPOS_BY_DAY.get(date, {})
        tip = f"{date} · {cnt} contributions" + (" · " + ", ".join(f"{k.split('/')[-1]} {v}" for k, v in repos.items()) if repos else "")
        out.append(f'<circle class="s" cx="{x:.1f}" cy="{yv:.1f}" r="{r:.1f}" fill="{t["amb"] if i == hub else t["star"]}" '
                   f'style="animation-delay:{rnd.uniform(0, 3):.2f}s"><title>{tip}</title></circle>')
    # per-repo commit strip (same 12 months as the sky)
    d0 = min(p[4] for p in pts) if pts else dt.date.today()
    per = {}
    for d, rp in REPOS_BY_DAY.items():
        if d >= d0:
            for k, v in rp.items():
                per[k] = per.get(k, 0) + v
    out.append(f'<line x1="24" x2="{W - 24}" y1="{SKY_B + 8}" y2="{SKY_B + 8}" stroke="{t["line"]}"/>')
    if per:
        top = sorted(per.items(), key=lambda kv: -kv[1])[:4]
        mx = top[0][1]
        colw = (W - 48) / len(top)
        for k, (name, v) in enumerate(top):
            x = 24 + k * colw
            nm = name.split("/")[-1]
            nm = nm[:24] + "…" if len(nm) > 25 else nm
            out.append(f'<text x="{x:.0f}" y="{SKY_B + 30}" font-size="11" style="fill:{t["fg"]}">{nm}</text>'
                       f'<rect class="bar" x="{x:.0f}" y="{SKY_B + 38}" width="{(colw - 60) * v / mx:.0f}" height="8" rx="2" '
                       f'fill="{t["star"]}" style="animation-delay:{k * .15:.2f}s"/>'
                       f'<text x="{x + (colw - 60) * v / mx + 6:.0f}" y="{SKY_B + 46}" font-size="11">{v}</text>')
        rest = sum(per.values()) - sum(v for _, v in top)
        foot = f"commits by repo · top {len(top)} of {len(per)}" + (f" · {rest} more elsewhere" if rest else "")
    else:
        foot = "commits by repo · (available when generated with the GitHub API)"
    out.append(f'<text x="24" y="28" font-size="12" style="fill:{t["fg"]}">✦ contribution constellation</text>'
               f'<text x="{W - 24}" y="28" font-size="11" text-anchor="end">'
               f'{n} stars · {len(order)} edges (Prim) · Σw = {total / 100:.2f}</text>'
               f'<text x="24" y="{H - 14}" font-size="10">one star per active day (hover for repos) · '
               f'<tspan style="fill:{t["amb"]}">hub</tspan> = highest-degree day · {foot}</text>')
    out.append("</svg>")
    return "".join(out)


# ───────────────────────── 3. Christmas range ─────────────────────────
SANTA = """
<g>
  <path d="M-46 6 Q-40 14 -22 14 L8 14 Q14 14 16 9" fill="none" stroke="#c9a227" stroke-width="1.6"/>
  <path d="M-42 -6 L-40 8 L-4 8 Q4 8 6 -2 L0 -2 L-2 2 L-36 2 L-36 -6 Z" fill="#c8102e" stroke="#7a0a1c" stroke-width=".8"/>
  <path d="M-40 -6 Q-44 -10 -40 -12" fill="none" stroke="#c9a227" stroke-width="1.2"/>
  <rect x="-34" y="-12" width="10" height="9" rx="2" fill="#2e7d32"/><rect x="-30" y="-12" width="2" height="9" fill="#ffd54f"/>
  <path d="M-22 -2 L-20 -14 Q-16 -18 -12 -14 L-10 -2 Z" fill="#c8102e"/>
  <circle cx="-16" cy="-18" r="3.6" fill="#f5d0b0"/>
  <path d="M-19.5 -17 Q-16 -10 -12.5 -17 Z" fill="#fff"/>
  <path d="M-20 -19 Q-16 -28 -10 -24 L-12 -20 Z" fill="#c8102e"/><circle cx="-9.5" cy="-24.5" r="1.6" fill="#fff"/>
  <rect x="-20.5" y="-20.5" width="9" height="2" rx="1" fill="#fff"/>
</g>"""


def _reindeer(x, nose=False):
    return (f'<g transform="translate({x},0)">'
            f'<ellipse cx="0" cy="0" rx="7" ry="3.6" fill="#8d5524"/>'
            f'<path d="M-4 2 L-6 8 M-2 2 L-1 8 M3 2 L2 8 M5 2 L7 8" stroke="#5d3a1a" stroke-width="1.2" class="legs"/>'
            f'<path d="M5 -1 L9 -6" stroke="#8d5524" stroke-width="2.4"/>'
            f'<ellipse cx="10.5" cy="-7" rx="3.2" ry="2.2" fill="#8d5524"/>'
            f'<path d="M9 -9 L8 -13 L6 -14 M8 -13 L10 -15 M11 -9 L12 -13 L14 -14 M12 -13 L11 -15" '
            f'stroke="#d7b98e" stroke-width=".9" fill="none"/>'
            f'<circle cx="13.6" cy="-6.6" r="{1.4 if nose else 1}" fill="{"#ff1e1e" if nose else "#3b2412"}"'
            f'{" class=\"nose\"" if nose else ""}/></g>')


def _smooth(pts):
    """Catmull-Rom → cubic Bézier path through pts."""
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def _tree(x, base, h, dark, rnd, lights=True):
    w = h * .55
    g = [f'<rect x="{x - 1.5:.1f}" y="{base - h * .12:.1f}" width="3" height="{h * .12:.1f}" fill="#5d4037"/>']
    green = "#1b4d2e" if dark else "#2e6b3f"
    for k in range(3):
        ty = base - h * .12 - k * h * .26
        tw = w * (1 - k * .25)
        g.append(f'<path d="M{x - tw / 2:.1f},{ty:.1f} L{x:.1f},{ty - h * .42:.1f} L{x + tw / 2:.1f},{ty:.1f} Z" fill="{green}"/>'
                 f'<path d="M{x - tw / 2 + 2:.1f},{ty - 1:.1f} Q{x:.1f},{ty - 5:.1f} {x + tw / 2 - 2:.1f},{ty - 1:.1f}" '
                 f'stroke="#fff" stroke-width="1.6" fill="none" opacity=".85"/>')
    if lights:
        for _ in range(int(h / 6)):
            ly = base - h * .15 - rnd.uniform(0, h * .65)
            spread = (base - h * .12 - ly) / (h * .85)
            lx = x + rnd.uniform(-1, 1) * w * .45 * (1 - spread)
            col = rnd.choice(["#ff5252", "#ffd54f", "#40c4ff", "#ff80ab", "#b2ff59"])
            g.append(f'<circle class="lt" cx="{lx:.1f}" cy="{ly:.1f}" r="1.3" fill="{col}" '
                     f'style="animation-delay:{rnd.uniform(0, 1.6):.2f}s"/>')
        g.append(f'<path d="M{x},{base - h * 1.02:.1f} l1.2,2.6 2.8,.3 -2.1,1.9 .6,2.8 -2.5,-1.4 -2.5,1.4 .6,-2.8 '
                 f'-2.1,-1.9 2.8,-.3 Z" fill="#ffd54f" class="lt"/>')
    return "".join(g)


BRICKS = [("#a8402f", "#7e2d21"), ("#b5543a", "#86391f"), ("#93362a", "#6b231a")]


def brick_defs():
    """Three brick-wall patterns (running bond) in slightly different reds."""
    out = []
    for k, (b, m) in enumerate(BRICKS):
        out.append(f'<pattern id="brick{k}" width="12" height="8" patternUnits="userSpaceOnUse">'
                   f'<rect width="12" height="8" fill="{b}"/>'
                   f'<path d="M0,0H12M0,4H12M3,0V4M9,4V8" stroke="{m}" stroke-width=".9"/></pattern>')
    return "".join(out)


def _stocking(x, y, col, delay):
    """A Christmas stocking hanging from (x, y), toe pointing right, swaying."""
    return (f'<g class="sock" style="animation-delay:{delay:.2f}s;transform-origin:{x:.1f}px {y:.1f}px">'
            f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{y + 3:.1f}" stroke="#444" stroke-width=".6"/>'
            f'<path d="M{x - 3:.1f},{y + 5:.1f} h6 v7 q0,2 2,2 h2 q2,0 2,2.5 q0,2.5 -2.5,2.5 h-6 q-3.5,0 -3.5,-3.5 Z" fill="{col}"/>'
            f'<rect x="{x - 3.6:.1f}" y="{y + 3:.1f}" width="7.2" height="3" rx="1.2" fill="#fff"/></g>')


def _house(cx, ground, bw, hh, rh, i, v, rnd):
    """Red-brick terraced house: gabled snowy roof with eave lights, chimney (smoking
    in months with commits), candle-lit windows, wreathed door, stockings on a garland."""
    x0, x1, yt = cx - bw / 2, cx + bw / 2, ground - hh
    g = [f'<g class="mt" style="animation-delay:{i * .07:.2f}s">',
         f'<rect x="{x0:.1f}" y="{yt:.1f}" width="{bw:.1f}" height="{hh:.1f}" fill="url(#brick{i % 3})"/>',
         f'<line x1="{x0:.1f}" x2="{x0:.1f}" y1="{yt:.1f}" y2="{ground}" stroke="#4a1d16" stroke-width="1.2"/>']
    floors = max(1, int(hh // 18))
    fh = hh / floors
    # stone cornice between floors
    for f in range(1, floors):
        y = ground - f * fh
        g.append(f'<rect x="{x0:.1f}" y="{y - 1.2:.1f}" width="{bw:.1f}" height="2.4" fill="#e8dcc8" opacity=".85"/>')
    # windows: white frame, warm light, snow on the sill
    for f in range(1, floors):
        y = ground - (f + .78) * fh
        wh = min(11, fh * .58)
        for wx in (cx - bw * .3, cx + bw * .14):
            ww = bw * .16
            lit = rnd.random() < .82
            g.append(f'<rect x="{wx - 1:.1f}" y="{y - 1:.1f}" width="{ww + 2:.1f}" height="{wh + 2:.1f}" fill="#f4efe6"/>'
                     f'<rect x="{wx:.1f}" y="{y:.1f}" width="{ww:.1f}" height="{wh:.1f}" '
                     f'fill="{"#ffd27a" if lit else "#2b3346"}"'
                     + (f' class="cw" style="animation-delay:{rnd.uniform(0, 1.8):.2f}s"' if lit else "") + '/>'
                     f'<line x1="{wx + ww / 2:.1f}" x2="{wx + ww / 2:.1f}" y1="{y:.1f}" y2="{y + wh:.1f}" stroke="#f4efe6" stroke-width=".8"/>'
                     f'<rect x="{wx - 2:.1f}" y="{y + wh:.1f}" width="{ww + 4:.1f}" height="2.2" rx="1" fill="#fff"/>')
    # door + wreath + steps
    dw, dh = bw * .2, min(15, fh * .75)
    g.append(f'<rect x="{cx - dw / 2 - 2:.1f}" y="{ground - dh - 2:.1f}" width="{dw + 4:.1f}" height="{dh + 2:.1f}" '
             f'rx="{dw / 2 + 2:.1f}" fill="#e8dcc8"/>'
             f'<rect x="{cx - dw / 2:.1f}" y="{ground - dh:.1f}" width="{dw:.1f}" height="{dh:.1f}" rx="{dw / 2:.1f}" '
             f'fill="{["#1f4d3a", "#2b3a67", "#5a2a20"][i % 3]}"/>'
             f'<circle cx="{cx:.1f}" cy="{ground - dh * .6:.1f}" r="{dw * .3:.1f}" fill="none" stroke="#2e7d32" stroke-width="1.8"/>'
             f'<circle cx="{cx:.1f}" cy="{ground - dh * .6 + dw * .3:.1f}" r="1.1" fill="#d32f2f"/>')
    if floors == 1:
        g.append(f'<rect x="{cx + bw * .2:.1f}" y="{ground - hh * .72:.1f}" width="{bw * .15:.1f}" height="{hh * .32:.1f}" '
                 f'fill="#ffd27a" class="cw"/>')
    # garland with stockings: under the first cornice (or under the eaves for one-floor houses)
    gy = (ground - fh + 4) if floors > 1 else (yt + 3)
    g.append(f'<path d="M{x0 + 2:.1f},{gy:.1f} Q{cx:.1f},{gy + 5:.1f} {x1 - 2:.1f},{gy:.1f}" stroke="#2e7d32" '
             f'stroke-width="2.2" fill="none"/>')
    cols = ["#d32f2f", "#2e7d32", "#c62828", "#f9a825"]
    for k, sx in enumerate((x0 + bw * .22, x1 - bw * .22)):
        sy = gy + 5 * 4 * ((sx - x0) / bw) * (1 - (sx - x0) / bw) / 2
        g.append(_stocking(sx, sy, cols[(i + k) % 4], rnd.uniform(0, 2)))
    # chimney (every house) + smoke when the month had commits
    chx, chw = cx + bw * .18, bw * .13
    g.append(f'<rect x="{chx:.1f}" y="{yt - rh * .85:.1f}" width="{chw:.1f}" height="{rh * .7:.1f}" fill="url(#brick{(i + 1) % 3})" '
             f'stroke="#4a1d16" stroke-width=".6"/>'
             f'<rect x="{chx - 1.5:.1f}" y="{yt - rh * .89:.1f}" width="{chw + 3:.1f}" height="3.5" fill="#e8dcc8"/>'
             f'<rect x="{chx - 1.5:.1f}" y="{yt - rh * .92:.1f}" width="{chw + 3:.1f}" height="2" rx="1" fill="#fff"/>')
    if v:
        for k in range(3):
            g.append(f'<circle class="sm" cx="{chx + chw / 2:.1f}" cy="{yt - rh * .95:.1f}" r="3" fill="#dfe6f2" '
                     f'style="animation-delay:{k:.0f}s"/>')
    # gabled roof (slate) with snow + eave lights
    g.append(f'<path d="M{x0 - 2:.1f},{yt:.1f} L{cx:.1f},{yt - rh:.1f} L{x1 + 2:.1f},{yt:.1f} Z" fill="#3d3a44"/>'
             f'<path d="M{x0 - 3:.1f},{yt + 1:.1f} L{cx:.1f},{yt - rh - 2:.1f} L{x1 + 3:.1f},{yt + 1:.1f} '
             f'L{x1 - 1:.1f},{yt - 3:.1f} L{cx:.1f},{yt - rh + 6:.1f} L{x0 + 1:.1f},{yt - 3:.1f} Z" fill="#fbfdff"/>')
    for k in range(1, 8):
        tt = k / 8
        for left in (True, False):
            lx = (x0 - 2) + (cx - x0 + 2) * tt if left else cx + (x1 + 2 - cx) * tt
            ly = yt - rh * tt if left else yt - rh + rh * tt
            g.append(f'<circle class="lt" cx="{lx:.1f}" cy="{ly + 3:.1f}" r="1.3" '
                     f'fill="{["#ff5252", "#ffd54f", "#40c4ff", "#69f0ae"][(k + i) % 4]}" '
                     f'style="animation-delay:{rnd.uniform(0, 1.4):.2f}s"/>')
    g.append("</g>")
    return "".join(g)


def _month_commits():
    """Last 12 months (incl. current): commits per month (contributions if repo data is missing)."""
    today = max(DAILY)
    m0 = today.replace(day=1)
    months = []
    for k in range(11, -1, -1):
        y, m = m0.year, m0.month - k
        while m <= 0:
            m += 12; y -= 1
        months.append(dt.date(y, m, 1))
    src = ({d: sum(v.values()) for d, v in REPOS_BY_DAY.items()} if REPOS_BY_DAY else DAILY)
    cnt = {m: 0 for m in months}
    for d, c in src.items():
        key = d.replace(day=1)
        if key in cnt and d <= today:
            cnt[key] += c
    return months, [cnt[m] for m in months], today, ("commits" if REPOS_BY_DAY else "contributions")


def xmas(grid, t):
    """A terrace of red-brick houses, one per month (facade height ∝ √commits), with
    chimneys, stockings and lights; the moon in the middle and Santa's sleigh over the roofs."""
    W, H = 900, 320
    dark = t is THEME["dark"]
    rnd = random.Random(2512)
    months, vals, today, unit = _month_commits()
    GROUND, TOP = H - 40, 96
    mx = max(vals) or 1
    step = W / 12
    sq = lambda v: math.sqrt(v / mx)

    sky = ("#0b1430", "#1d2b5a", "#3a3f7a") if dark else ("#9cc3e6", "#cfe3f5", "#f3f8fc")
    lit, shade, rock = (("#e8eefb", "#9fb0d3", "#5b6b92") if dark else ("#ffffff", "#c3d3e8", "#7d93b2"))
    txt = "#e5e7eb" if dark else "#1f2328"
    edge = "#7f93bb" if dark else "#8aa3c4"
    css = ("@keyframes fall{from{transform:translate(0,-20px)}to{transform:translate(var(--dx),340px)}}"
           ".fl{animation:fall linear infinite}"
           "@keyframes tw{50%{opacity:.25}}.st{animation:tw 2.6s ease-in-out infinite}"
           "@keyframes blink{50%{opacity:.2}}.lt{animation:blink 1.4s steps(2) infinite}"
           "@keyframes gallop{50%{transform:translateY(-1.5px)}}.team{animation:gallop .35s ease-in-out infinite}"
           "@keyframes glow{50%{opacity:.4}}.nose{animation:glow .8s ease-in-out infinite}"
           "@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}"
           ".mt{transform-box:fill-box;transform-origin:bottom;animation:rise 1.2s cubic-bezier(.2,.8,.2,1) both}"
           "@keyframes smoke{0%{transform:translate(0,0) scale(.6);opacity:.7}100%{transform:translate(8px,-26px) scale(1.6);opacity:0}}"
           ".sm{transform-box:fill-box;transform-origin:center;animation:smoke 3s ease-out infinite}"
           "@keyframes candle{0%,100%{opacity:1}40%{opacity:.75}70%{opacity:.9}}.cw{animation:candle 1.8s ease-in-out infinite}")
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         f'<style>text{{font-family:{MONO}}}{css}</style><defs>'
         f'<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{sky[0]}"/>'
         f'<stop offset=".6" stop-color="{sky[1]}"/><stop offset="1" stop-color="{sky[2]}"/></linearGradient>'
         f'<radialGradient id="moon"><stop offset="0" stop-color="#fffbe6"/><stop offset=".35" stop-color="#fff3c4" stop-opacity=".9"/>'
         f'<stop offset="1" stop-color="#fff3c4" stop-opacity="0"/></radialGradient>'
         f'{brick_defs()}<clipPath id="card"><rect width="{W}" height="{H}" rx="12"/></clipPath></defs>',
         '<g clip-path="url(#card)">', f'<rect width="{W}" height="{H}" fill="url(#sky)"/>']
    if dark:
        for _ in range(70):
            o.append(f'<circle class="st" cx="{rnd.uniform(0, W):.0f}" cy="{rnd.uniform(0, H * .5):.0f}" '
                     f'r="{rnd.uniform(.4, 1.2):.1f}" fill="#fff" style="animation-delay:{rnd.uniform(0, 2.6):.1f}s"/>')
        o.append(f'<circle cx="{W / 2}" cy="58" r="58" fill="url(#moon)"/><circle cx="{W / 2}" cy="58" r="22" fill="#fff8dc"/>'
                 f'<circle cx="{W / 2 - 7}" cy="52" r="4" fill="#efe6c2"/><circle cx="{W / 2 + 6}" cy="64" r="3" fill="#efe6c2"/>')
    else:
        o.append(f'<circle cx="{W / 2}" cy="58" r="48" fill="#fff" opacity=".55"/><circle cx="{W / 2}" cy="58" r="22" fill="#fff"/>')

    # snowy street
    o.append(f'<rect x="0" y="{GROUND}" width="{W}" height="{H - GROUND}" fill="#f1f6fd"/>'
             f'<path d="M0,{GROUND} Q{W * .25},{GROUND - 5} {W * .5},{GROUND} T{W},{GROUND}" fill="#f1f6fd"/>')
    # one house per month; facade height ∝ √commits
    peaks = []
    for i, v in enumerate(vals):
        cx = step * (i + .5)
        bw = step                                       # terraced: houses share walls
        rh = bw * .42                                   # gabled roof
        hh = 20 + (GROUND - TOP - rh - 20) * sq(v)      # facade height
        top = GROUND - hh - rh
        peaks.append((cx, top, hh, v, i))
        o.append(_house(cx, GROUND, bw, hh, rh, i, v, rnd))
        o.append(f'<text x="{cx:.0f}" y="{top - 10:.0f}" font-size="11" font-weight="700" text-anchor="middle" '
                 f'fill="{txt}">{v}</text>'
                 f'<text x="{cx:.0f}" y="{H - 10}" font-size="10" text-anchor="middle" fill="#5b7396">'
                 f'{months[i].strftime("%b")}</text>')
    # sleigh over the rooftops
    fly = [(-160, peaks[0][1] - 50)] + [(cx - 40, top - 40) for cx, top, *_ in peaks] + [(W + 160, peaks[-1][1] - 60)]
    team = (SANTA + "".join(_reindeer(x, nose=(x == 70)) for x in (22, 46, 70)) +
            '<path d="M16 8 Q20 2 24 1 M16 8 L70 -2" stroke="#c9a227" stroke-width=".8" fill="none"/>')
    o.append(f'<g><g class="team">{team}</g><animateMotion dur="14s" repeatCount="indefinite" path="{_smooth(fly)}"/></g>')
    for k in range(6):
        o.append(f'<circle r="{1.6 - k * .2:.1f}" fill="#ffe082" opacity="{.9 - k * .13:.2f}">'
                 f'<animateMotion dur="14s" begin="-{(k + 1) * .12:.2f}s" repeatCount="indefinite" path="{_smooth(fly)}"/></circle>')
    for _ in range(90):
        r = rnd.uniform(.8, 2.4)
        o.append(f'<circle class="fl" cx="{rnd.uniform(0, W):.0f}" cy="0" r="{r:.1f}" fill="#fff" opacity="{rnd.uniform(.5, .95):.2f}" '
                 f'style="--dx:{rnd.uniform(-30, 30):.0f}px;animation-duration:{rnd.uniform(6, 14):.1f}s;'
                 f'animation-delay:-{rnd.uniform(0, 14):.1f}s"/>')
    o.append(f'<rect x="14" y="12" width="360" height="56" rx="8" fill="{"#0b1430" if dark else "#ffffff"}" opacity=".55"/>'
             f'<text x="24" y="30" font-size="13" font-weight="700" fill="{txt}">🎄 the commit village · {today.year}</text>'
             f'<text x="24" y="45" font-size="10" fill="{txt}" opacity=".8">one house per month · '
             f'height ∝ √{unit} · {sum(vals)} in 12 months</text>'
             f'<text x="24" y="60" font-size="10" fill="{txt}" opacity=".8">merry commits &amp; a happy new yield ✦</text></g>'
             f'<rect width="{W}" height="{H}" rx="12" fill="none" stroke="{t["line"]}"/></svg>')
    return "".join(o)


# ───────────────────────── 4. analytics card ─────────────────────────
def _streaks():
    d1 = max(DAILY)
    days_ = sorted(DAILY)
    longest = run = 0
    prev = None
    for d in days_:
        if DAILY[d] > 0:
            run = run + 1 if prev and (d - prev).days == 1 and DAILY[prev] > 0 else 1
            longest = max(longest, run)
        prev = d
    cur, d = 0, d1 if DAILY.get(d1, 0) > 0 else d1 - dt.timedelta(days=1)
    while DAILY.get(d, 0) > 0:
        cur += 1; d -= dt.timedelta(days=1)
    return cur, longest


def stats(grid, t):
    """Terminal-style analytics card: year totals, streaks, top languages, weekday rhythm."""
    W, H = 900, 250
    cc = STATS.get("contributionsCollection", {})
    repos = STATS.get("repositories", {})
    year = [c for d, c in DAILY.items() if d > max(DAILY) - dt.timedelta(days=365)]
    cur, longest = _streaks()
    stars = sum(n["stargazerCount"] for n in repos.get("nodes", []))
    rows = [("contributions (1y)", sum(year)),
            ("commits", cc.get("totalCommitContributions", "—")),
            ("pull requests", cc.get("totalPullRequestContributions", "—")),
            ("issues", cc.get("totalIssueContributions", "—")),
            ("code reviews", cc.get("totalPullRequestReviewContributions", "—")),
            ("repos committed to", cc.get("totalRepositoriesWithContributedCommits", "—")),
            ("current streak", f"{cur} d"), ("longest streak", f"{longest} d"),
            ("active days (1y)", sum(1 for c in year if c > 0)),
            ("stars earned", stars if repos else "—")]
    css = ("@keyframes gx{from{transform:scaleX(0)}to{transform:scaleX(1)}}"
           ".gx{transform-box:fill-box;transform-origin:left;animation:gx 1s ease-out both}"
           "@keyframes gy{from{transform:scaleY(0)}to{transform:scaleY(1)}}"
           ".gy{transform-box:fill-box;transform-origin:bottom;animation:gy .9s ease-out both}"
           "@keyframes bl{50%{opacity:0}}.cur{animation:bl 1s steps(1) infinite}")
    o = [svg_open(W, H, t, css),
         f'<text x="24" y="30" font-size="13" style="fill:{t["mute"]}">$ <tspan style="fill:{t["acc"]}">gh</tspan> '
         f'analytics --user ghism137<tspan class="cur" style="fill:{t["acc"]}">▌</tspan></text>',
         f'<line x1="300" x2="300" y1="46" y2="{H - 20}" stroke="{t["line"]}"/>',
         f'<line x1="610" x2="610" y1="46" y2="{H - 20}" stroke="{t["line"]}"/>']
    # column 1: key / value
    for k, (lab, val) in enumerate(rows):
        y = 58 + k * 18
        o.append(f'<text x="24" y="{y}" font-size="12">{lab}</text>'
                 f'<text x="280" y="{y}" font-size="12" text-anchor="end" style="fill:{t["fg"]};font-weight:700">{val}</text>')
    # column 2: top languages (bytes across public, non-fork repos)
    o.append(f'<text x="320" y="58" font-size="12" style="fill:{t["amb"]}"># top languages</text>')
    lang = {}
    for n in repos.get("nodes", []):
        for e in n["languages"]["edges"]:
            nm = e["node"]["name"]
            lang.setdefault(nm, [0, e["node"]["color"] or t["acc"]])[0] += e["size"]
    top = sorted(lang.items(), key=lambda kv: -kv[1][0])[:6]
    tot = sum(v[0] for _, v in top) or 1
    if top:
        x = 320
        for k, (nm, (sz, col)) in enumerate(top):
            w = 270 * sz / tot
            o.append(f'<rect class="gx" x="{x:.1f}" y="70" width="{max(w, 1):.1f}" height="10" fill="{col}" '
                     f'style="animation-delay:{k * .12:.2f}s"/>')
            x += w
        for k, (nm, (sz, col)) in enumerate(top):
            y = 104 + k * 20
            o.append(f'<circle cx="326" cy="{y - 4}" r="5" fill="{col}"/>'
                     f'<text x="338" y="{y}" font-size="12" style="fill:{t["fg"]}">{nm}</text>'
                     f'<text x="590" y="{y}" font-size="12" text-anchor="end">{100 * sz / tot:.1f}%</text>')
    else:
        o.append(f'<text x="320" y="90" font-size="11">available when generated with the GitHub API</text>')
    # column 3: weekday rhythm over the last year
    o.append(f'<text x="630" y="58" font-size="12" style="fill:{t["amb"]}"># weekly rhythm (1y)</text>')
    wk = [0] * 7
    for d, c in DAILY.items():
        if d > max(DAILY) - dt.timedelta(days=365):
            wk[(d.weekday() + 1) % 7] += c
    mx = max(wk) or 1
    names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    best = wk.index(max(wk))
    for k, v in enumerate(wk):
        bx, bh = 634 + k * 36, 120 * v / mx
        o.append(f'<rect class="gy" x="{bx}" y="{196 - bh:.1f}" width="24" height="{max(bh, 1):.1f}" rx="3" '
                 f'fill="{t["amb"] if k == best else t["acc"]}" opacity="{1 if k == best else .75}" '
                 f'style="animation-delay:{k * .08:.2f}s"><title>{names[k]}: {v}</title></rect>'
                 f'<text x="{bx + 12}" y="{190 - bh:.1f}" font-size="10" text-anchor="middle">{v}</text>'
                 f'<text x="{bx + 12}" y="212" font-size="10" text-anchor="middle">{names[k]}</text>')
    o.append(f'<text x="630" y="{H - 14}" font-size="10">busiest: <tspan style="fill:{t["amb"]}">{names[best]}</tspan>'
             f' · {100 * max(wk) / (sum(wk) or 1):.0f}% of the year</text></svg>')
    return "".join(o)


WIDGETS = {"ticker": ticker, "stars": stars, "xmas": xmas, "stats": stats}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="ghism137")
    ap.add_argument("--out", default="dist")
    ap.add_argument("--from-svg")
    ap.add_argument("--only", nargs="*", default=list(WIDGETS))
    a = ap.parse_args()
    grid = from_duck_svg(a.from_svg, dt.date.today()) if a.from_svg else fetch(a.user, os.environ["GITHUB_TOKEN"])
    os.makedirs(a.out, exist_ok=True)
    for name in a.only:
        for theme in ("light", "dark"):
            fn = f"{name}.svg" if theme == "light" else f"{name}-dark.svg"
            with open(os.path.join(a.out, fn), "w", encoding="utf-8") as f:
                f.write(WIDGETS[name](grid, THEME[theme]))
    print("OK ->", a.out, a.only)


if __name__ == "__main__":
    main()
