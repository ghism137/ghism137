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
FRAMES = [("1W", 7, "day"), ("1M", 30, "day"), ("1Y", 364, "week"), ("ALL", None, "month")]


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
CLUSTER = {"light": ["#0a7c42", "#b35c00", "#2563eb", "#9333ea", "#c2410c", "#0e7490"],
           "dark": ["#39d98a", "#ffb347", "#60a5fa", "#c084fc", "#ff6b6b", "#22d3ee"]}


def stars(grid, t):
    """Active days are stars at (week, weekday). Build the MST with Prim, then cut the
    longest edges (single-linkage clustering): each remaining component is one
    'constellation' = one burst of work, labelled with its dates and top repo."""
    W, H = 900, 300
    pal = CLUSTER["dark" if t is THEME["dark"] else "light"]
    rnd = random.Random(137)
    act = [d for d in days(grid) if d[2] > 0]
    ncol = len(grid)
    pts = [(40 + (W - 80) * (c + rnd.uniform(-.3, .3)) / max(ncol - 1, 1),
            72 + (H - 130) * (r + rnd.uniform(-.35, .35)) / 6, lvl, cnt, date)
           for c, r, cnt, lvl, date in act]
    n = len(pts)
    inT, best, par, order = [False] * n, [math.inf] * n, [-1] * n, []
    best[0] = 0
    for _ in range(n):
        u = min((i for i in range(n) if not inT[i]), key=lambda i: best[i])
        inT[u] = True
        if par[u] >= 0:
            order.append((par[u], u, best[u]))
        for v in range(n):
            if not inT[v]:
                dd = math.dist(pts[u][:2], pts[v][:2])
                if dd < best[v]:
                    best[v], par[v] = dd, u
    # single-linkage cut: drop edges much longer than the typical edge (max 5 cuts)
    ws = sorted(w for *_, w in order)
    med = ws[len(ws) // 2] if ws else 0
    cut = {e for e in sorted(order, key=lambda e: -e[2])[:5] if e[2] > 3 * med}
    parent = list(range(n))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for e in order:
        if e not in cut:
            parent[find(e[0])] = find(e[1])
    comps = {}
    for i in range(n):
        comps.setdefault(find(i), []).append(i)
    clusters = sorted(comps.values(), key=lambda m: min(pts[i][4] for i in m))
    cid = {i: k for k, m in enumerate(clusters) for i in m}

    step = 0.09
    css = ("@keyframes tw{50%{opacity:.4}}.s{animation:tw 3s ease-in-out infinite}"
           "@keyframes dr{to{stroke-dashoffset:0}}.e{animation:dr .5s ease forwards}"
           "@keyframes fi{to{opacity:1}}.lb{opacity:0;animation:fi .6s ease forwards}")
    out = [svg_open(W, H, t, css), f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="{t["sky"]}"/>']
    rs = random.Random(7)
    for _ in range(110):
        out.append(f'<circle cx="{rs.uniform(0, W):.0f}" cy="{rs.uniform(40, H - 30):.0f}" r=".6" fill="{t["mute"]}" opacity=".45"/>')
    for i, (a_, b_, w) in enumerate(order):
        L = w
        if (a_, b_, w) in cut:
            style = f'stroke="{t["edge"]}" stroke-width="1" stroke-dasharray="3 5" opacity=".7"'
            out.append(f'<line x1="{pts[a_][0]:.1f}" y1="{pts[a_][1]:.1f}" x2="{pts[b_][0]:.1f}" y2="{pts[b_][1]:.1f}" {style}/>')
            continue
        col = pal[cid[a_] % len(pal)]
        out.append(f'<line class="e" x1="{pts[a_][0]:.1f}" y1="{pts[a_][1]:.1f}" x2="{pts[b_][0]:.1f}" y2="{pts[b_][1]:.1f}" '
                   f'stroke="{col}" stroke-opacity=".7" stroke-width="1.4" stroke-dasharray="{L:.1f}" stroke-dashoffset="{L:.1f}" '
                   f'style="animation-delay:{i * step:.2f}s"/>')
    for i, (x, yv, lvl, cnt, date) in enumerate(pts):
        col = pal[cid[i] % len(pal)]
        out.append(f'<circle class="s" cx="{x:.1f}" cy="{yv:.1f}" r="{1.6 + lvl * 0.9:.1f}" fill="{col}" '
                   f'style="animation-delay:{rnd.uniform(0, 3):.2f}s"><title>{date} · {cnt} contributions</title></circle>')
    # cluster labels above each constellation
    t_end = len(order) * step
    for k, m in enumerate(clusters):
        xs = [pts[i][0] for i in m]; ys = [pts[i][1] for i in m]
        ds_ = sorted(pts[i][4] for i in m)
        cnt = sum(pts[i][3] for i in m)
        repo_c = {}
        for d in ds_:
            for rname, c in REPOS_BY_DAY.get(d, {}).items():
                repo_c[rname] = repo_c.get(rname, 0) + c
        top = max(repo_c, key=repo_c.get).split("/")[-1] if repo_c else ""
        top = (top[:22] + "…") if len(top) > 23 else top
        span = ds_[0].strftime("%b %d") if ds_[0] == ds_[-1] else f'{ds_[0].strftime("%b %d")}–{ds_[-1].strftime("%b %d")}'
        line = f"{span} · {cnt}" + (f" · {top}" if top else "")
        half = len(line) * 3.1 + 6
        cx = min(max(sum(xs) / len(xs), 24 + half), W - 24 - half)
        ly = 52 + (k % 2) * 14 if len(m) > 1 else min(ys) - 10
        col = pal[k % len(pal)]
        out.append(f'<text class="lb" x="{cx:.0f}" y="{ly:.0f}" font-size="10" text-anchor="middle" '
                   f'style="fill:{col};animation-delay:{t_end * .6:.1f}s">{line}</text>')
    out.append(f'<text x="24" y="28" font-size="12" style="fill:{t["fg"]}">✦ contribution constellations</text>'
               f'<text x="{W - 24}" y="28" font-size="11" text-anchor="end">'
               f'{n} active days · {len(clusters)} clusters · MST − {len(cut)} longest edges</text>'
               f'<text x="24" y="{H - 12}" font-size="11">x = week · y = weekday · star size = activity · '
               f'dashed = edges cut by single-linkage clustering</text>')
    out.append("</svg>")
    return "".join(out)


WIDGETS = {"ticker": ticker, "stars": stars}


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
