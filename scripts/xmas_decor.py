#!/usr/bin/env python3
"""
Seasonal decoration for the profile README.
Reads assets/banner-{light,dark}.svg and writes:
  assets/banner-xmas-{light,dark}.svg  — banner + Santa hat, string lights, snowfall, pines, snowdrift
  assets/garland.svg                   — section divider with blinking lights
After the holidays, point the README back to banner-{light,dark}.svg.
"""
import random

W, H = 1200, 280
BULBS = ["#ff5252", "#ffd54f", "#40c4ff", "#69f0ae", "#ff80ab"]

CSS = ("@keyframes fall{from{transform:translate(0,-10px)}to{transform:translate(var(--dx),300px)}}"
       ".fl{animation:fall linear infinite}"
       "@keyframes blink{0%,100%{opacity:1}50%{opacity:.25}}.bl{animation:blink 1.6s ease-in-out infinite}"
       "@keyframes sway{50%{transform:rotate(-4deg)}}.hat{transform-box:fill-box;transform-origin:20% 100%;"
       "animation:sway 3s ease-in-out infinite}")


def lights(x0, x1, y, sag, n, rnd, r=3.4):
    """A sagging string of bulbs between x0 and x1 (parabola), split into `n` swags."""
    seg = (x1 - x0) / n
    path, bulbs = [], []
    for k in range(n):
        a, b = x0 + k * seg, x0 + (k + 1) * seg
        path.append(f"M{a:.1f},{y} Q{(a + b) / 2:.1f},{y + 2 * sag} {b:.1f},{y}")
        for j in range(1, 6):
            tt = j / 6
            bx = a + tt * seg
            by = y + 4 * sag * tt * (1 - tt)  # quadratic Bézier with control at 2*sag
            c = BULBS[(k * 5 + j) % len(BULBS)]
            bulbs.append(f'<g class="bl" style="animation-delay:{rnd.uniform(0, 1.6):.2f}s">'
                         f'<rect x="{bx - 1.6:.1f}" y="{by - 1:.1f}" width="3.2" height="3" fill="#555"/>'
                         f'<ellipse cx="{bx:.1f}" cy="{by + 5:.1f}" rx="{r * .75:.1f}" ry="{r:.1f}" fill="{c}"/>'
                         f'<circle cx="{bx:.1f}" cy="{by + 5:.1f}" r="{r * 2.2:.1f}" fill="{c}" opacity=".18"/></g>')
    return (f'<path d="{" ".join(path)}" stroke="#3b4a3f" stroke-width="1.3" fill="none"/>' + "".join(bulbs))


def pine(x, base, h, snow=True):
    w = h * .6
    g = [f'<rect x="{x - 2:.1f}" y="{base - h * .12:.1f}" width="4" height="{h * .12:.1f}" fill="#5d4037"/>']
    for k in range(3):
        ty = base - h * .12 - k * h * .25
        tw = w * (1 - k * .26)
        g.append(f'<path d="M{x - tw / 2:.1f},{ty:.1f} L{x:.1f},{ty - h * .42:.1f} L{x + tw / 2:.1f},{ty:.1f} Z" fill="#2e6b3f"/>')
        if snow:
            g.append(f'<path d="M{x - tw / 2 + 3:.1f},{ty - 1:.1f} Q{x:.1f},{ty - 6:.1f} {x + tw / 2 - 3:.1f},{ty - 1:.1f}" '
                     f'stroke="#fff" stroke-width="2" fill="none"/>')
    g.append(f'<path d="M{x},{base - h * 1.03:.1f} l1.5,3.2 3.5,.4 -2.6,2.4 .8,3.4 -3.2,-1.8 -3.2,1.8 .8,-3.4 '
             f'-2.6,-2.4 3.5,-.4 Z" fill="#ffd54f" class="bl"/>')
    return "".join(g)


HAT = ('<g class="hat"><path d="M0,22 Q4,2 22,-2 Q36,-4 44,10 Q40,6 34,8 Q26,10 30,22 Z" fill="#d32f2f"/>'
       '<path d="M22,-2 Q32,-6 40,4" stroke="#b71c1c" stroke-width="1.2" fill="none"/>'
       '<circle cx="45" cy="12" r="5" fill="#fff"/>'
       '<rect x="-4" y="18" width="40" height="9" rx="4.5" fill="#fff"/></g>')


def banner(src, dst, dark):
    rnd = random.Random(1225)
    s = open(src, encoding="utf-8").read()
    head, body = s.split("<style>", 1)
    style, rest = body.split("</style>", 1)
    flake = "#ffffff" if dark else "#a9c4e4"
    snow = "".join(
        f'<circle class="fl" cx="{rnd.uniform(0, W):.0f}" cy="0" r="{rnd.uniform(.8, 2.6):.1f}" fill="{flake}" '
        f'opacity="{rnd.uniform(.45, .95):.2f}" style="--dx:{rnd.uniform(-25, 25):.0f}px;'
        f'animation-duration:{rnd.uniform(5, 12):.1f}s;animation-delay:-{rnd.uniform(0, 12):.1f}s"/>'
        for _ in range(110))
    drift = (f'<path d="M0,{H - 16} Q90,{H - 30} 200,{H - 18} T420,{H - 20} T700,{H - 16} T980,{H - 22} T{W},{H - 18} '
             f'L{W},{H} L0,{H} Z" fill="{"#e9f1fb" if dark else "#eef4fb"}" stroke="{"none" if dark else "#d3e0ef"}" opacity="{.9 if dark else 1}"/>')
    trees = pine(1122, H - 12, 64) + pine(1165, H - 10, 44) + pine(1085, H - 12, 38)
    # hat sits on the "g" of "(ghism)" (title at x=40, baseline 122, 36px mono ≈ 21.6px/char)
    hat = f'<g transform="translate(372,80) rotate(-12) scale(.72)">{HAT}</g>'
    garland = lights(0, W, 36, 9, 8, rnd)
    clip = f'<clipPath id="xc"><rect width="{W}" height="{H}" rx="14"/></clipPath>'
    out = (head + "<style>" + style + CSS + "</style>" + rest.replace("</svg>", "")
           + f'<defs>{clip}</defs><g clip-path="url(#xc)">{drift}{trees}{garland}{snow}</g>{hat}</svg>')
    open(dst, "w", encoding="utf-8").write(out)


def garland_divider(dst):
    rnd = random.Random(24)
    gw, gh = 900, 46
    holly = "".join(
        f'<g transform="translate({x},6)"><path d="M0,6 q-8,-6 -14,0 q6,2 4,8 q6,-2 10,-8Z" fill="#2e7d32"/>'
        f'<path d="M0,6 q8,-6 14,0 q-6,2 -4,8 q-6,-2 -10,-8Z" fill="#388e3c"/>'
        f'<circle cx="-2" cy="6" r="2.6" fill="#d32f2f"/><circle cx="2.5" cy="4" r="2.6" fill="#e53935"/></g>'
        for x in (8, gw / 2, gw - 8))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{gw}" height="{gh}" viewBox="0 0 {gw} {gh}">'
           f'<style>{CSS}</style>{lights(8, gw - 8, 10, 8, 6, rnd, r=3)}{holly}</svg>')
    open(dst, "w", encoding="utf-8").write(svg)


if __name__ == "__main__":
    for th in ("light", "dark"):
        banner(f"assets/banner-{th}.svg", f"assets/banner-xmas-{th}.svg", th == "dark")
    garland_divider("assets/garland.svg")
    print("ok")
