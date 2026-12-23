#!/usr/bin/env python3
"""
Contribution widgets for the profile README — each one is an animated SVG
(light + dark) built from the real GitHub contribution calendar.

    ticker   $GHISM candlestick chart (price = EMA of daily contributions)
    stars    active days as stars, joined by a minimum spanning tree (Prim order)
    life     Conway's Game of Life seeded with the contribution grid (B3/S23)
    swim     a duck swims across the grid; commit cells ripple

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
                  water=["#dbeafe", "#bfdbfe", "#93c5fd", "#60a5fa", "#2563eb"],
                  sky="#f3f1ea", star="#0a7c42", edge="#b9b29c"),
    "dark": dict(bg="#0b0f0c", panel="#0f1512", line="#1f2a24", fg="#d7e3dc", mute="#6b7d73",
                 acc="#39d98a", amb="#ffb347", red="#ff6b6b",
                 levels=["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
                 water=["#0b1a2e", "#102a4c", "#16406f", "#1f5ea3", "#3b82f6"],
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


# ───────────────────────── 3. Game of Life ─────────────────────────
def life(grid, t, gens=48, frame=0.28):
    C, R = len(grid), 7
    board = [[1 if (grid[c][r] and grid[c][r][1] > 0) else 0 for c in range(C)] for r in range(R)]
    hist, seen = [board], {}
    for g in range(gens):
        key = tuple(map(tuple, board))
        if key in seen:
            break
        seen[key] = g
        nb = [[0] * C for _ in range(R)]
        for r in range(R):
            for c in range(C):
                s = sum(board[(r + dr) % R][(c + dc) % C] for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                        if dr or dc)
                nb[r][c] = 1 if (s == 3 or (board[r][c] and s == 2)) else 0
        board = nb
        hist.append(board)
    hist += [hist[-1]] * 6  # hold the last frame
    G = len(hist)
    dur = G * frame
    CELL, PITCH, MX, MY = 11, 14, 24, 44
    W, H = MX * 2 + C * PITCH - 3, MY + R * PITCH + 34
    out = [svg_open(W, H, t)]
    dead, alive = t["levels"][0], t["levels"][3]
    seed_col = {(r, c): t["levels"][grid[c][r][1]] if grid[c][r] else dead for r in range(R) for c in range(C)}
    for r in range(R):
        for c in range(C):
            vals = [seed_col[(r, c)]] + [alive if h[r][c] else dead for h in hist[1:]]
            x, yv = MX + c * PITCH, MY + r * PITCH
            if len(set(vals)) == 1:
                out.append(f'<rect x="{x}" y="{yv}" width="{CELL}" height="{CELL}" rx="2" fill="{vals[0]}"/>')
            else:
                out.append(f'<rect x="{x}" y="{yv}" width="{CELL}" height="{CELL}" rx="2" fill="{vals[0]}">'
                           f'<animate attributeName="fill" values="{";".join(vals)}" dur="{dur:.2f}s" '
                           f'calcMode="discrete" repeatCount="indefinite"/></rect>')
    pop = [sum(map(sum, h)) for h in hist]
    out.append(f'<text x="{MX}" y="28" font-size="12" style="fill:{t["fg"]}">▦ game of life · seeded by my commits</text>'
               f'<text x="{W - MX}" y="28" font-size="11" text-anchor="end">rule B3/S23 · torus · gen 0→{G - 7}</text>')
    # generation counter: one text per frame, toggled with discrete animation
    for g in range(G):
        vis = ";".join("visible" if i == g else "hidden" for i in range(G))
        out.append(f'<text x="{MX}" y="{H - 12}" font-size="11" visibility="hidden">gen {min(g, G - 7):>2} · population {pop[g]}'
                   f'<animate attributeName="visibility" values="{vis}" dur="{dur:.2f}s" calcMode="discrete" '
                   f'repeatCount="indefinite"/></text>')
    out.append("</svg>")
    return "".join(out)


# ───────────────────────── 6. swimming duck ─────────────────────────
DUCK = """<g class="bob"><path d="M-8 1 L-12 -3 L-7 4 Z" fill="#F5C518" stroke="#C99700" stroke-width=".6"/>
<ellipse cx="-1" cy="3" rx="7.5" ry="5.2" fill="#FFD43B" stroke="#C99700" stroke-width=".6"/>
<ellipse cx="-2.5" cy="3" rx="3.8" ry="2.3" fill="#F5C518"/>
<circle cx="4.5" cy="-4" r="4.3" fill="#FFD43B" stroke="#C99700" stroke-width=".6"/>
<path d="M8.2 -5 L12.8 -3.6 L8.2 -1.8 Z" fill="#FF8C1A"/><circle cx="5.6" cy="-5" r="1" fill="#1f2328"/></g>"""


def swim(grid, t, step=0.06, pause=2.0):
    CELL, PITCH, MX, MY = 11, 14, 22, 40
    C = len(grid)
    W, H = MX * 2 + C * PITCH - 3, MY + 7 * PITCH + 34
    path = [(c, r) for c in range(C) for r in (range(7) if c % 2 == 0 else range(6, -1, -1))]
    T = len(path) * step + pause
    pct = lambda s: f"{100 * s / T:.3f}%"
    css, body = [], []
    for i, (c, r) in enumerate(path):
        v = grid[c][r]
        if not v:
            continue
        x, yv = MX + c * PITCH, MY + r * PITCH
        lvl = v[1]
        body.append(f'<rect x="{x}" y="{yv}" width="{CELL}" height="{CELL}" rx="2" fill="{t["water"][min(lvl, 4)]}"/>')
        if lvl > 0:
            t0 = (i + .5) * step
            a, b = pct(t0), pct(min(t0 + 1.6, T - .01))
            css.append(f"@keyframes r{i}{{0%,{a}{{transform:scale(0);opacity:0}}{pct(t0 + .02)}{{transform:scale(.1);opacity:.9}}"
                       f"{b},100%{{transform:scale(1);opacity:0}}}}"
                       f".r{i}{{transform-box:fill-box;transform-origin:center;animation:r{i} {T:.2f}s linear infinite}}")
            cx, cy = x + CELL / 2, yv + CELL / 2
            body.append(f'<circle class="r{i}" cx="{cx}" cy="{cy}" r="{6 + 3 * lvl}" fill="none" stroke="{t["water"][4]}" stroke-width="1.6"/>')
    frames = "".join(f"{pct(i * step)}{{transform:translate({MX + c * PITCH + CELL / 2:.1f}px,{MY + r * PITCH + CELL / 2:.1f}px)}}"
                     for i, (c, r) in enumerate(path))
    lc, lr = path[-1]
    frames += f"100%{{transform:translate({MX + lc * PITCH + 40:.1f}px,{MY + lr * PITCH + CELL / 2:.1f}px)}}"
    css.append(f"@keyframes walk{{{frames}}}.duck{{animation:walk {T:.2f}s linear infinite}}"
               "@keyframes bob{from{transform:translateY(0) rotate(-3deg)}to{transform:translateY(-1.2px) rotate(3deg)}}"
               ".bob{animation:bob .5s ease-in-out infinite alternate}")
    total = sum(d[2] for d in days(grid))
    out = [svg_open(W, H, t, "".join(css)), *body,
           f'<g class="duck"><g transform="scale(1.3)">{DUCK}</g></g>',
           f'<text x="{MX}" y="26" font-size="12" style="fill:{t["fg"]}">🦆 duck pond · every ripple is a commit day</text>',
           f'<text x="{MX}" y="{H - 12}" font-size="11">{total} contributions · deeper water = busier day</text></svg>']
    return "".join(out)


WIDGETS = {"ticker": ticker, "stars": stars, "life": life, "swim": swim}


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
