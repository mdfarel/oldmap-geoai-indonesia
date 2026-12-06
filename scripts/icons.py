"""Hand-drawn monoline icons (ink line + solid dots), drawn from code so they stay original.
-> public/assets/icons.js (inline SVG strings, currentColor), public/assets/favicon.svg, favicon-64.png, apple-touch-icon.png"""
import json, math, random

def wobble(pts, seed, amp=0.9, step=2.2, closed=False):
    """resample a polyline and push it off the ideal line with smooth noise, like a pen line"""
    rnd = random.Random(seed); ph = [rnd.uniform(0, 6.28) for _ in range(6)]
    if closed: pts = pts + [pts[0]]
    out = []; t = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0); n = max(1, int(L / step))
        nx, ny = (-(y1 - y0) / L, (x1 - x0) / L) if L else (0, 0)
        for k in range(n):
            u = k / n; t += L / n
            d = amp * (math.sin(t * 0.11 + ph[0]) * 0.6 + math.sin(t * 0.37 + ph[1]) * 0.3 + math.sin(t * 0.9 + ph[2]) * 0.1)
            out.append((x0 + (x1 - x0) * u + nx * d, y0 + (y1 - y0) * u + ny * d))
    out.append(pts[-1] if not closed else out[0])
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in out) + (" Z" if closed else "")

def arc(cx, cy, r, a0, a1, n=24):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]

def dashes(pts, on=6, off=5):
    segs, cur, acc, draw = [], [pts[0]], 0, True
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0); pos = 0
        while pos < L:
            lim = (on if draw else off) - acc; take = min(lim, L - pos); pos += take; acc += take
            p = (x0 + (x1 - x0) * pos / L, y0 + (y1 - y0) * pos / L)
            if draw: cur.append(p)
            if acc >= (on if draw else off):
                if draw: segs.append(cur)
                draw = not draw; acc = 0; cur = [p]
    if draw and len(cur) > 1: segs.append(cur)
    return segs

def dot(x, y, r=4.2): return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="currentColor"/>'

ICONS = {}
def icon(name, lines, dots=(), closed=(), sw=3.2):
    paths = [wobble(p, f"{name}{i}") for i, p in enumerate(lines)] + [wobble(p, f"{name}c{i}", closed=True) for i, p in enumerate(closed)]
    body = "".join(f'<path d="{d}"/>' for d in paths)
    ICONS[name] = (f'<svg viewBox="0 0 100 100" fill="none" stroke="currentColor" stroke-width="{sw}" stroke-linecap="round" '
                   f'stroke-linejoin="round" aria-hidden="true">{body}{"".join(dot(*d) for d in dots)}</svg>')

# folded map with a dotted route: the general "old map" mark (also the favicon)
route = dashes([(24, 70), (36, 56), (50, 50), (62, 40), (74, 33)], 6, 5)
icon("peta", [[(38, 17), (38, 79)], [(62, 25), (62, 87)]] + route,
     dots=[(22, 72, 5), (76, 31, 5)], closed=[[(14, 25), (38, 17), (62, 25), (86, 17), (86, 79), (62, 87), (38, 79), (14, 87)]])
# bastion fort with a wavy moat
fort = []
for k in range(4):
    a = 45 + 90 * k
    for da, r in ((-30, 21), (0, 40), (30, 21)):
        fort.append((50 + r * math.cos(math.radians(a + da)), 46 + r * math.sin(math.radians(a + da))))
moat = [(8 + i * 2, 92 + 2.2 * math.sin(i * 0.7)) for i in range(43)]
icon("benteng", [moat], dots=[(50, 46, 5)], closed=[fort])
# canal through plots, with trees as dots
icon("kanal", [[(8, 46), (92, 46)], [(8, 56), (92, 56)], [(30, 14), (30, 40)], [(56, 14), (56, 40)], [(78, 14), (78, 40)],
               [(22, 62), (22, 88)], [(48, 62), (48, 88)], [(72, 62), (72, 88)]],
     dots=[(18, 24, 3.4), (42, 30, 3.4), (66, 22, 3.4), (36, 76, 3.4), (60, 72, 3.4), (85, 80, 3.4)])
# great square with a monument in the middle
icon("lapangan", [[(24, 24), (44, 44)], [(76, 24), (56, 44)], [(24, 76), (44, 56)], [(76, 76), (56, 56)]],
     dots=[(50, 50, 6.5)], closed=[[(18, 18), (82, 18), (82, 82), (18, 82)]])
# railway running off to the horizon
sleepers = [[(36 - k * 3.6 + 0, 24 + k * 14), (64 + k * 3.6, 24 + k * 14)] for k in range(5)]
icon("rel", [[(44, 12), (26, 92)], [(56, 12), (74, 92)]] + sleepers, dots=[(50, 12, 4.5)])
# garden suburb: roundabout, curving streets, trees
icon("taman", [arc(50, 50, 14, 0, 360), [(50, 36), (48, 22), (40, 8)], [(64, 50), (78, 46), (92, 36)], [(50, 64), (54, 80), (62, 94)],
               [(36, 50), (22, 56), (8, 66)]], dots=[(22, 26, 4), (78, 74, 4), (76, 20, 3.4), (24, 82, 3.4)])
# satellite with signal arcs
icon("satelit", [[(42, 42), (30, 30)], [(58, 58), (70, 70)], [(16, 32), (32, 16)], [(68, 84), (84, 68)],
                 arc(50, 50, 30, 105, 165), arc(50, 50, 42, 108, 162)],
     dots=[(50, 50, 4.5)], closed=[[(50, 34), (66, 50), (50, 66), (34, 50)], [(10, 26), (26, 10), (38, 22), (22, 38)], [(62, 78), (78, 62), (90, 74), (74, 90)]])
# coast: waves above a dashed old shoreline
icon("pesisir", [[(8 + i * 2, 20 + 2.5 * math.sin(i * 0.6)) for i in range(43)], [(8 + i * 2, 36 + 2.5 * math.sin(i * 0.6 + 1)) for i in range(43)]]
     + dashes([(8, 60), (30, 54), (52, 62), (74, 54), (92, 58)], 7, 5) + [[(14, 84), (86, 84)]], dots=[(30, 72, 3.4), (58, 74, 3.4), (80, 70, 3.4)])
# joglo pavilion for a kraton
icon("kraton", [[(10, 50), (30, 26), (70, 26), (90, 50)], [(30, 26), (40, 14), (60, 14), (70, 26)], [(10, 50), (90, 50)],
                [(26, 50), (26, 82)], [(42, 50), (42, 82)], [(58, 50), (58, 82)], [(74, 50), (74, 82)], [(12, 88), (88, 88)]], dots=[(50, 8, 3.8)])
# contour lines around a summit
def blob(cx, cy, r, seed):
    rnd = random.Random(seed); ph = rnd.uniform(0, 6)
    return [(cx + r * (1 + 0.16 * math.sin(3 * t + ph)) * math.cos(t), cy + r * 0.8 * (1 + 0.16 * math.sin(3 * t + ph)) * math.sin(t))
            for t in [i * 2 * math.pi / 48 for i in range(48)]]
icon("topografi", [], dots=[(52, 50, 4.5)], closed=[blob(50, 52, 40, 1), blob(51, 51, 26, 2), blob(52, 50, 13, 3)])
# tram under its wire
icon("trem", [[(6, 14), (94, 14)], [(42, 30), (50, 14)], [(58, 30), (50, 14)], [(6, 82), (94, 82)], [(30, 44), (30, 56)], [(50, 44), (50, 56)], [(70, 44), (70, 56)]],
     dots=[(32, 76, 5), (68, 76, 5)], closed=[[(18, 30), (82, 30), (86, 70), (14, 70)]])
# military map grid with a crosshair
icon("grid", [[(36, 10), (36, 90)], [(64, 10), (64, 90)], [(10, 36), (90, 36)], [(10, 64), (90, 64)], arc(50, 50, 12, 0, 360)],
     dots=[(50, 50, 4)], closed=[[(10, 10), (90, 10), (90, 90), (10, 90)]], sw=3)

# theme switch: auto (half-inked circle), light (sun), dark (crescent)
half=[(50 + 30 * math.cos(math.radians(a)), 50 + 30 * math.sin(math.radians(a))) for a in range(90, 271, 6)]
icon("otomatis", [[(50, 20), (50, 80)], [(42, 26), (42, 74)], [(34, 34), (34, 66)]], closed=[arc(50, 50, 30, 0, 360)[:-1]], sw=6)
rays=[[(50 + 30 * math.cos(math.radians(a)), 50 + 30 * math.sin(math.radians(a))), (50 + 42 * math.cos(math.radians(a)), 50 + 42 * math.sin(math.radians(a)))] for a in range(0, 360, 45)]
icon("terang", rays, closed=[arc(50, 50, 17, 0, 360)[:-1]], sw=6)
moon=arc(50, 50, 32, 60, 300, 30) + arc(66, 50, 26, 220, 140, 30)[::1]
def crescent(c1=(50, 50), r1=32, c2=(66, 40), r2=26):
    d = math.dist(c1, c2); a = (r1**2 - r2**2 + d**2) / (2 * d); h = math.sqrt(r1**2 - a**2)
    mx = c1[0] + a * (c2[0] - c1[0]) / d; my = c1[1] + a * (c2[1] - c1[1]) / d
    P = [(mx + h * (c2[1] - c1[1]) / d, my - h * (c2[0] - c1[0]) / d), (mx - h * (c2[1] - c1[1]) / d, my + h * (c2[0] - c1[0]) / d)]
    ang = lambda c, p: math.degrees(math.atan2(p[1] - c[1], p[0] - c[0]))
    a0, a1 = ang(c1, P[0]), ang(c1, P[1]); b0, b1 = ang(c2, P[1]), ang(c2, P[0])
    while a1 < a0: a1 += 360
    outer = [(c1[0] + r1 * math.cos(math.radians(a0 + (a1 - a0) * k / 40)), c1[1] + r1 * math.sin(math.radians(a0 + (a1 - a0) * k / 40))) for k in range(41)]
    if (a1 - a0) < 180: outer = [(c1[0] + r1 * math.cos(math.radians(a0 - (360 - (a1 - a0)) * k / 40)), c1[1] + r1 * math.sin(math.radians(a0 - (360 - (a1 - a0)) * k / 40))) for k in range(41)]
    while b1 > b0: b1 -= 360
    inner = [(c2[0] + r2 * math.cos(math.radians(b0 + (b1 - b0) * k / 30)), c2[1] + r2 * math.sin(math.radians(b0 + (b1 - b0) * k / 30))) for k in range(31)]
    if abs(b1 - b0) > 180: inner = [(c2[0] + r2 * math.cos(math.radians(b0 + (b1 - b0 + 360) * k / 30)), c2[1] + r2 * math.sin(math.radians(b0 + (b1 - b0 + 360) * k / 30))) for k in range(31)]
    return outer + inner[1:-1]
icon("gelap", [], closed=[crescent()], sw=6)

open("public/assets/icons.js", "w").write("window.OLDMAP_ICONS=" + json.dumps(ICONS) + ";\n")
# favicon: ink map on paper
fav = ICONS["peta"].replace('viewBox="0 0 100 100"', 'viewBox="-8 -8 116 116"').replace('stroke-width="3.2"', 'stroke-width="7"').replace("currentColor", "#1d2327")
fav = fav.replace('aria-hidden="true">', 'aria-hidden="true"><rect x="-8" y="-8" width="116" height="116" rx="22" fill="#f6f4ef" stroke="none"/>', 1)
fav = fav.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
open("public/assets/favicon.svg", "w").write(fav)
print(len(ICONS), "icons")
