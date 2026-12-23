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
QUERY = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
totalContributions weeks{contributionDays{date contributionCount contributionLevel weekday}}}}}}"""


def fetch(user, token):
    body = json.dumps({"query": QUERY, "variables": {"login": user}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body,
                                 headers={"Authorization": f"bearer {token}"})
    with urllib.request.urlopen(req) as r:
        cal = json.load(r)["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    grid = []
    for w in cal["weeks"]:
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
    return grid


def days(grid):
    return [(c, r, *v) for c, col in enumerate(grid) for r, v in enumerate(col) if v]


def svg_open(w, h, t, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<style>text{{font-family:{MONO};fill:{t["mute"]}}}{css}</style>'
            f'<rect width="{w}" height="{h}" rx="12" fill="{t["bg"]}" stroke="{t["line"]}"/>')


# ───────────────────────── 1. $GHISM ticker ─────────────────────────
def ticker(grid, t):
    W, H = 900, 300
    X0, X1, Y0, Y1, VOL = 56, W - 24, 70, 218, 40
    ds = sorted(days(grid), key=lambda d: d[4])
    alpha = 0.3
    ema, path = 0.0, []
    for d in ds:
        ema = alpha * d[2] + (1 - alpha) * ema
        path.append((d[4], ema, d[2]))
    weeks = {}
    for date, p, c in path:
        k = date - dt.timedelta(days=(date.weekday() + 1) % 7)
        weeks.setdefault(k, []).append((p, c))
    keys = sorted(weeks)
    candles, prev = [], 0.0
    for k in keys:
        ps = [p for p, _ in weeks[k]]
        candles.append(dict(o=prev, c=ps[-1], h=max([prev] + ps), l=min([prev] + ps),
                            v=sum(c for _, c in weeks[k]), d=k))
        prev = ps[-1]
    hi = max(cd["h"] for cd in candles) or 1
    vmax = max(cd["v"] for cd in candles) or 1
    n = len(candles)
    bw = (X1 - X0) / n
    y = lambda p: Y1 - (Y1 - Y0) * p / hi
    css = ("@keyframes up{from{opacity:0;transform:scaleY(0)}to{opacity:1;transform:scaleY(1)}}"
           ".cd{transform-box:fill-box;transform-origin:bottom;opacity:0;animation:up .35s ease-out forwards}")
    out = [svg_open(W, H, t, css)]
    for i in range(5):  # grid
        gy = Y0 + (Y1 - Y0) * i / 4
        out.append(f'<line x1="{X0}" x2="{X1}" y1="{gy:.1f}" y2="{gy:.1f}" stroke="{t["line"]}" stroke-dasharray="2 4"/>')
        out.append(f'<text x="{X0 - 8}" y="{gy + 4:.1f}" font-size="10" text-anchor="end">{hi * (1 - i / 4):.1f}</text>')
    last_m = None
    for i, cd in enumerate(candles):
        cx = X0 + bw * (i + .5)
        up = cd["c"] >= cd["o"]
        col = t["acc"] if up else t["red"]
        delay = f"animation-delay:{i * 0.06:.2f}s"
        top, bot = y(max(cd["o"], cd["c"])), y(min(cd["o"], cd["c"]))
        out.append(f'<g class="cd" style="{delay}">'
                   f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y(cd["h"]):.1f}" y2="{y(cd["l"]):.1f}" stroke="{col}"/>'
                   f'<rect x="{cx - bw * .32:.1f}" y="{top:.1f}" width="{bw * .64:.1f}" height="{max(bot - top, 1.2):.1f}" fill="{col}"/>'
                   f'<rect x="{cx - bw * .32:.1f}" y="{H - 24 - VOL * cd["v"] / vmax:.1f}" width="{bw * .64:.1f}" '
                   f'height="{VOL * cd["v"] / vmax:.1f}" fill="{col}" opacity=".35"/></g>')
        if cd["d"].month != last_m and cd["d"].day <= 7:
            out.append(f'<text x="{cx:.1f}" y="{Y1 + 14}" font-size="10" text-anchor="middle">{cd["d"].strftime("%b")}</text>')
        last_m = cd["d"].month if cd["d"].day <= 7 else last_m
    # 4-week moving average of closes
    ma = []
    for i in range(n):
        w = [c["c"] for c in candles[max(0, i - 3):i + 1]]
        ma.append(sum(w) / len(w))
    pts = " ".join(f"{X0 + bw * (i + .5):.1f},{y(m):.1f}" for i, m in enumerate(ma))
    L = sum(math.dist((X0 + bw * (i + .5), y(ma[i])), (X0 + bw * (i + 1.5), y(ma[i + 1]))) for i in range(n - 1))
    out.append(f'<polyline points="{pts}" fill="none" stroke="{t["amb"]}" stroke-width="1.6" '
               f'stroke-dasharray="{L:.0f}" stroke-dashoffset="{L:.0f}">'
               f'<animate attributeName="stroke-dashoffset" from="{L:.0f}" to="0" begin="0.5s" dur="{n * 0.06:.1f}s" fill="freeze"/></polyline>')
    last, before = candles[-1]["c"], candles[-2]["c"] if n > 1 else 0
    chg = last - before
    total = sum(d[2] for d in ds)
    sign, colr = ("▲", t["acc"]) if chg >= 0 else ("▼", t["red"])
    out.append(f'<text x="24" y="34" font-size="20" font-weight="700" fill="{t["fg"]}" style="fill:{t["fg"]}">$GHISM</text>'
               f'<text x="124" y="34" font-size="20" font-weight="700" style="fill:{t["fg"]}">{last:.2f}</text>'
               f'<text x="196" y="34" font-size="14" style="fill:{colr}">{sign} {abs(chg):.2f} WoW</text>'
               f'<text x="{W - 24}" y="34" font-size="11" text-anchor="end">VOL {total} · 52W HI {hi:.2f}</text>'
               f'<text x="24" y="54" font-size="11">GitHub contributions exchange · price = EMA(α=0.3) of daily commits · '
               f'<tspan style="fill:{t["amb"]}">— MA(4w)</tspan></text>')
    out.append("</svg>")
    return "".join(out)


# ───────────────────────── 2. MST constellation ─────────────────────────
def stars(grid, t):
    W, H = 900, 260
    rnd = random.Random(137)
    ds = days(grid)
    act = [d for d in ds if d[2] > 0]
    ncol = len(grid)
    pts = []
    for c, r, cnt, lvl, date in act:
        x = 40 + (W - 80) * (c + rnd.uniform(-.35, .35)) / max(ncol - 1, 1)
        yv = 46 + (H - 92) * (r + rnd.uniform(-.4, .4)) / 6
        pts.append((x, yv, lvl, cnt, date))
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
    T = len(order) * step + 4
    css = (f"@keyframes tw{{50%{{opacity:.35}}}}.s{{animation:tw 3s ease-in-out infinite}}"
           f"@keyframes dr{{to{{stroke-dashoffset:0}}}}.e{{animation:dr .5s ease forwards}}")
    out = [svg_open(W, H, t, css),
           f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="{t["sky"]}"/>']
    rs = random.Random(7)
    for _ in range(120):  # background dust
        out.append(f'<circle cx="{rs.uniform(0, W):.0f}" cy="{rs.uniform(0, H):.0f}" r=".6" fill="{t["mute"]}" opacity=".5"/>')
    for i, (a, b) in enumerate(order):
        L = math.dist(pts[a][:2], pts[b][:2])
        out.append(f'<line class="e" x1="{pts[a][0]:.1f}" y1="{pts[a][1]:.1f}" x2="{pts[b][0]:.1f}" y2="{pts[b][1]:.1f}" '
                   f'stroke="{t["edge"]}" stroke-width="1.2" stroke-dasharray="{L:.1f}" stroke-dashoffset="{L:.1f}" '
                   f'style="animation-delay:{i * step:.2f}s"/>')
    deg = [0] * n
    for a, b in order:
        deg[a] += 1; deg[b] += 1
    hub = deg.index(max(deg)) if n else 0
    for i, (x, yv, lvl, cnt, date) in enumerate(pts):
        r = 1.4 + lvl * 0.9 + (2.5 if i == hub else 0)
        col = t["amb"] if i == hub else t["star"]
        out.append(f'<circle class="s" cx="{x:.1f}" cy="{yv:.1f}" r="{r:.1f}" fill="{col}" '
                   f'style="animation-delay:{rnd.uniform(0, 3):.2f}s"><title>{date} · {cnt}</title></circle>')
    out.append(f'<text x="24" y="28" font-size="12" style="fill:{t["fg"]}">✦ contribution constellation</text>'
               f'<text x="{W - 24}" y="28" font-size="11" text-anchor="end">'
               f'{n} stars · {len(order)} edges (Prim) · Σw = {total / 100:.2f}</text>'
               f'<text x="24" y="{H - 14}" font-size="11">one star per active day · '
               f'<tspan style="fill:{t["amb"]}">hub</tspan> = highest-degree day · '
               f'T* = argmin Σ w(u,v)</text>')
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
