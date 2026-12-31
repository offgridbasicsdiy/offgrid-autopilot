"""Code-drawn stylised scenes (the no-model fallback). Cartoon look: glowing gradients, neon rim light,
simple round-faced characters. Every scene is a pure function of (beat, seed), 1080x1920, cairo.

Scene names (the script's "scene" field picks one):
  sun, earth_space, satellite, radio_tower, city_night, city_dark, power_lines, aurora_sky, character,
  volcano, ocean, moon, ice, home_dark, asteroid, desert, storm, lab
"""
import math
import random

import cairocffi as cairo
from PIL import Image

W, H = 1080, 1920
SCENES = ["sun", "earth_space", "satellite", "radio_tower", "city_night", "city_dark", "power_lines", "aurora_sky",
          "character", "volcano", "ocean", "moon", "ice", "home_dark", "asteroid", "desert", "storm", "lab"]


def hx(h, a=1.0):
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)


def vgrad(ctx, stops, y0=0, y1=H):
    g = cairo.LinearGradient(0, y0, 0, y1)
    for o, c in stops:
        g.add_color_stop_rgba(o, *hx(c))
    ctx.set_source(g); ctx.rectangle(0, 0, W, H); ctx.fill()


def glow(ctx, x, y, r, color, a=0.9):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    c = hx(color)
    g.add_color_stop_rgba(0, c[0], c[1], c[2], a)
    g.add_color_stop_rgba(0.35, c[0], c[1], c[2], a * 0.45)
    g.add_color_stop_rgba(1, c[0], c[1], c[2], 0)
    ctx.set_source(g); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.fill()


def disc(ctx, x, y, r, inner, outer, rim=None, lw=0):
    g = cairo.RadialGradient(x - r * 0.35, y - r * 0.35, r * 0.1, x, y, r)
    g.add_color_stop_rgba(0, *hx(inner)); g.add_color_stop_rgba(1, *hx(outer))
    ctx.set_source(g); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.fill()
    if rim:
        ctx.set_source_rgba(*hx(rim)); ctx.set_line_width(lw or r * 0.04); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.stroke()


def stars(ctx, rnd, n=180, y1=H, color="#ffffff"):
    for _ in range(n):
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, y1), rnd.uniform(1, 3.4)
        ctx.set_source_rgba(*hx(color, rnd.uniform(0.3, 1))); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.fill()


def hills(ctx, rnd, y, amp, color, n=6):
    ctx.move_to(0, H); ctx.line_to(0, y)
    xs = [i * W / n for i in range(n + 1)]
    pts = [(x, y + rnd.uniform(-amp, amp)) for x in xs]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        ctx.curve_to(x0 + (x1 - x0) / 2, y0, x0 + (x1 - x0) / 2, y1, x1, y1)
    ctx.line_to(W, H); ctx.close_path(); ctx.set_source_rgba(*hx(color)); ctx.fill()


def skyline(ctx, rnd, base, lit=True, color="#1b1236", win="#ffd36b", tall=700):
    x = -20
    while x < W:
        w = rnd.uniform(90, 190); h = rnd.uniform(tall * 0.35, tall)
        ctx.set_source_rgba(*hx(color)); ctx.rectangle(x, base - h, w, h + 400); ctx.fill()
        ctx.set_source_rgba(*hx("#ff4fd8", 0.55)); ctx.set_line_width(4); ctx.move_to(x + 2, base - h); ctx.line_to(x + w - 2, base - h); ctx.stroke()
        for wy in range(int(base - h + 30), int(base - 20), 46):
            for wx in range(int(x + 16), int(x + w - 24), 34):
                on = lit and rnd.random() < 0.62
                ctx.set_source_rgba(*hx(win if on else "#2b2450", 0.95 if on else 0.8)); ctx.rectangle(wx, wy, 18, 24); ctx.fill()
        x += w + rnd.uniform(4, 18)


def character(ctx, cx, cy, s=1.0, mood="shocked", hoodie="#2f7de1", hair="#3a2618", look=(0, -1)):
    """Round-faced cartoon person (head centre cx,cy; s=1 -> head radius 170)."""
    r = 170 * s
    # body
    ctx.set_source_rgba(*hx(hoodie)); bot = max(cy + r * 3.2, H + 60)
    ctx.move_to(cx - r * 1.25, bot); ctx.curve_to(cx - r * 1.3, cy + r * 1.3, cx - r * 0.8, cy + r * 0.9, cx, cy + r * 0.9)
    ctx.curve_to(cx + r * 0.8, cy + r * 0.9, cx + r * 1.3, cy + r * 1.3, cx + r * 1.25, bot); ctx.close_path(); ctx.fill()
    ctx.set_source_rgba(0, 0, 0, 0.25); ctx.set_line_width(6 * s); ctx.move_to(cx, cy + r * 1.05); ctx.line_to(cx, bot); ctx.stroke()
    # head with rim light
    glow(ctx, cx, cy, r * 1.5, "#ff9a3c", 0.25)
    disc(ctx, cx, cy, r, "#ffffff", "#e9e1dc", rim="#1a1a1a", lw=7 * s)
    # hair
    ctx.set_source_rgba(*hx(hair)); ctx.arc(cx, cy, r * 1.02, math.pi * 1.05, math.pi * 1.95); ctx.curve_to(cx + r * 0.5, cy - r * 0.55, cx - r * 0.3, cy - r * 0.45, cx - r * 0.98, cy - r * 0.2); ctx.close_path(); ctx.fill()
    ex, ey = look[0] * 8 * s, look[1] * 8 * s
    # eyes
    for dx in (-0.36, 0.36):
        if mood == "shocked":
            ctx.set_source_rgba(1, 1, 1, 1); ctx.arc(cx + dx * r, cy + 0.02 * r, 0.2 * r, 0, 2 * math.pi); ctx.fill()
            ctx.set_source_rgba(0.1, 0.1, 0.1, 1); ctx.set_line_width(5 * s); ctx.arc(cx + dx * r, cy + 0.02 * r, 0.2 * r, 0, 2 * math.pi); ctx.stroke()
            ctx.arc(cx + dx * r + ex, cy + 0.02 * r + ey, 0.07 * r, 0, 2 * math.pi); ctx.fill()
        else:
            ctx.set_source_rgba(0.1, 0.1, 0.1, 1); ctx.arc(cx + dx * r + ex, cy + 0.02 * r + ey, 0.075 * r, 0, 2 * math.pi); ctx.fill()
        # brows
        tilt = {"shocked": -0.12, "worried": 0.14, "happy": -0.05, "smug": 0.0, "neutral": 0.0}.get(mood, 0)
        ctx.set_line_width(9 * s); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(cx + (dx - 0.14) * r, cy - (0.3 - (tilt if dx < 0 else -tilt)) * r); ctx.line_to(cx + (dx + 0.14) * r, cy - (0.3 + (tilt if dx < 0 else -tilt)) * r); ctx.stroke()
    # mouth
    ctx.set_source_rgba(0.1, 0.1, 0.1, 1)
    if mood == "shocked":
        ctx.save(); ctx.translate(cx, cy + 0.45 * r); ctx.scale(1, 1.3); ctx.arc(0, 0, 0.11 * r, 0, 2 * math.pi); ctx.restore(); ctx.fill()
    elif mood == "happy":
        ctx.set_line_width(8 * s); ctx.arc(cx, cy + 0.3 * r, 0.22 * r, 0.15 * math.pi, 0.85 * math.pi); ctx.stroke()
    elif mood == "worried":
        ctx.set_line_width(8 * s); ctx.arc(cx, cy + 0.62 * r, 0.2 * r, 1.2 * math.pi, 1.8 * math.pi); ctx.stroke()
    else:
        ctx.set_line_width(8 * s); ctx.move_to(cx - 0.12 * r, cy + 0.45 * r); ctx.line_to(cx + 0.12 * r, cy + 0.45 * r); ctx.stroke()


def tower(ctx, x, base, h, color="#2a1d3d", lw=10):
    ctx.set_source_rgba(*hx(color)); ctx.set_line_width(lw); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    top = base - h
    ctx.move_to(x - h * 0.18, base); ctx.line_to(x, top); ctx.line_to(x + h * 0.18, base); ctx.stroke()
    for f in (0.25, 0.5, 0.75):
        y = top + (base - top) * f; half = h * 0.18 * f
        ctx.move_to(x - half, y); ctx.line_to(x + half, y); ctx.stroke()
        ctx.move_to(x - half, y); ctx.line_to(x + h * 0.18 * (f + 0.25), y + (base - top) * 0.25); ctx.stroke()
    ctx.move_to(x - h * 0.16, top + h * 0.12); ctx.line_to(x + h * 0.16, top + h * 0.12); ctx.stroke()
    return top


def spark(ctx, rnd, x, y, size, color="#fff3a0"):
    glow(ctx, x, y, size * 2.2, "#ffb030", 0.8)
    ctx.set_source_rgba(*hx(color)); ctx.set_line_width(max(2, size * 0.08))
    for _ in range(9):
        a = rnd.uniform(0, 2 * math.pi); L = rnd.uniform(0.4, 1.0) * size
        ctx.move_to(x, y); ctx.line_to(x + math.cos(a) * L, y + math.sin(a) * L); ctx.stroke()


def bolt(ctx, rnd, x0, y0, x1, y1, color="#d9f6ff", lw=8):
    pts = [(x0, y0)]
    for i in range(1, 9):
        f = i / 9
        pts.append((x0 + (x1 - x0) * f + rnd.uniform(-60, 60), y0 + (y1 - y0) * f))
    pts.append((x1, y1))
    for w, a in ((lw * 4, 0.18), (lw, 1)):
        ctx.set_source_rgba(*hx(color, a)); ctx.set_line_width(w); ctx.move_to(*pts[0])
        for p in pts[1:]:
            ctx.line_to(*p)
        ctx.stroke()


# ---------------- scenes ----------------
def s_sun(ctx, rnd, b):
    vgrad(ctx, [(0, "#12001f"), (0.6, "#3a0623"), (1, "#0a0010")]); stars(ctx, rnd, 220)
    cx, cy, r = W * 0.5, H * 0.42, 360
    glow(ctx, cx, cy, r * 2.4, "#ff7a1a", 0.9)
    disc(ctx, cx, cy, r, "#fff1a8", "#ff6a00")
    for _ in range(40):  # granulation
        a, d = rnd.uniform(0, 2 * math.pi), rnd.uniform(0, r * 0.85)
        ctx.set_source_rgba(*hx("#ff3d00", 0.25)); ctx.arc(cx + math.cos(a) * d, cy + math.sin(a) * d, rnd.uniform(15, 45), 0, 2 * math.pi); ctx.fill()
    # flare loop
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for w, c in ((70, ("#ff9a00", 0.35)), (34, ("#ffd04d", 0.9)), (12, ("#ffffff", 0.9))):
        ctx.set_source_rgba(*hx(*c)); ctx.set_line_width(w)
        ctx.move_to(cx + r * 0.55, cy - r * 0.75); ctx.curve_to(cx + r * 1.3, cy - r * 1.9, cx + r * 2.0, cy - r * 0.6, cx + r * 0.92, cy - r * 0.2); ctx.stroke()
    if "earth" in b.get("image", "").lower():
        disc(ctx, W * 0.82, H * 0.82, 70, "#7fd3ff", "#1b5fd1", rim="#9be7ff", lw=5)


def _earth(ctx, rnd, cx, cy, r, night=False):
    glow(ctx, cx, cy, r * 1.35, "#49b6ff", 0.7)
    disc(ctx, cx, cy, r, "#6fd0ff" if not night else "#24408a", "#0f3d9e" if not night else "#081a45")
    ctx.save(); ctx.arc(cx, cy, r, 0, 2 * math.pi); ctx.clip()
    for _ in range(7):
        ctx.set_source_rgba(*hx("#3fbf6a" if not night else "#1d4a3a", 0.95))
        x, y = cx + rnd.uniform(-r, r) * 0.8, cy + rnd.uniform(-r, r) * 0.8
        ctx.save(); ctx.translate(x, y); ctx.rotate(rnd.uniform(0, 3)); ctx.scale(rnd.uniform(0.6, 1.6), rnd.uniform(0.4, 1)); ctx.arc(0, 0, r * 0.28, 0, 2 * math.pi); ctx.restore(); ctx.fill()
    if night:
        for _ in range(90):
            ctx.set_source_rgba(*hx("#ffd36b", rnd.uniform(0.5, 1))); ctx.arc(cx + rnd.uniform(-r, r) * 0.8, cy + rnd.uniform(-r, r) * 0.8, rnd.uniform(2, 5), 0, 2 * math.pi); ctx.fill()
    g = cairo.LinearGradient(cx - r, cy, cx + r, cy); g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0.05, 0.55)
    ctx.set_source(g); ctx.paint()
    ctx.restore()


def s_earth_space(ctx, rnd, b):
    vgrad(ctx, [(0, "#05021a"), (1, "#16063a")]); stars(ctx, rnd, 260)
    txt = b.get("image", "").lower()
    if any(k in txt for k in ("plasma", "cme", "cloud", "storm", "hit", "smash", "field")):
        for i in range(6):  # incoming plasma
            glow(ctx, W * 0.15 + i * 30, H * 0.18 + i * 60, 420 - i * 40, "#ff5a1f", 0.35)
        ctx.set_line_width(6)
        for k in range(1, 6):  # magnetic field lines
            ctx.set_source_rgba(*hx("#7cf7ff", 0.55)); ctx.save(); ctx.translate(W * 0.55, H * 0.58); ctx.scale(1 + k * 0.5, 0.6 + k * 0.32)
            ctx.arc(0, 0, 200, 0, 2 * math.pi); ctx.restore(); ctx.stroke()
    _earth(ctx, rnd, W * 0.55, H * 0.58, 300, night="night" in txt or "dark" in txt)


def s_satellite(ctx, rnd, b):
    vgrad(ctx, [(0, "#040218"), (1, "#1a0b3d")]); stars(ctx, rnd, 220)
    _earth(ctx, rnd, W * 0.5, H * 1.15, 900)
    cx, cy = W * 0.5, H * 0.4
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(-0.25)
    for sx in (-1, 1):
        ctx.set_source_rgba(*hx("#2a5bd7")); ctx.rectangle(sx * 110 if sx > 0 else -410, -70, 300, 140); ctx.fill()
        ctx.set_source_rgba(*hx("#9fd8ff", 0.7)); ctx.set_line_width(4)
        for i in range(1, 6):
            x = (sx * 110 if sx > 0 else -410) + i * 50; ctx.move_to(x, -70); ctx.line_to(x, 70); ctx.stroke()
    disc(ctx, 0, 0, 120, "#ffe9a8", "#c98a1d", rim="#3a2a10", lw=6)
    ctx.restore()
    if any(k in b.get("fx", "") + b.get("image", "") for k in ("spark", "fry", "zap", "particle")):
        for _ in range(4):
            spark(ctx, rnd, cx + rnd.uniform(-300, 300), cy + rnd.uniform(-120, 120), rnd.uniform(40, 90))


def s_radio_tower(ctx, rnd, b):
    vgrad(ctx, [(0, "#1b0838"), (0.55, "#7a1e5a"), (1, "#ff8a3d")]); stars(ctx, rnd, 80, y1=H * 0.5)
    hills(ctx, rnd, H * 0.8, 40, "#2a0f2e")
    top = tower(ctx, W * 0.5, H * 0.84, 1050, "#160a24", 14)
    glow(ctx, W * 0.5, top, 90, "#ff2d55", 1)
    ctx.set_line_width(10)
    for k in range(1, 5):
        ctx.set_source_rgba(*hx("#7cf7ff", 0.8 - k * 0.15)); ctx.arc(W * 0.5, top, 110 * k, -2.4, -0.7); ctx.stroke()
    for _ in range(3):
        spark(ctx, rnd, W * 0.5 + rnd.uniform(-160, 160), top + rnd.uniform(60, 400), 60)


def s_city_night(ctx, rnd, b, lit=True):
    vgrad(ctx, [(0, "#0d0628"), (0.6, "#3b0f5c" if lit else "#120a24"), (1, "#ff6a3d" if lit else "#1a1030")])
    stars(ctx, rnd, 120, y1=H * 0.5)
    if "aurora" in b.get("image", "").lower() or b.get("fx") == "aurora":
        _aurora(ctx, rnd)
    skyline(ctx, rnd, H * 0.92, lit=False, color="#2a1650", tall=900)
    if not lit:
        glow(ctx, W * 0.75, H * 0.16, 260, "#cfd8ff", 0.55); disc(ctx, W * 0.75, H * 0.16, 70, "#f4f1e8", "#aab0c8")
    skyline(ctx, rnd, H * 1.0, lit=lit, color="#160c2e", tall=760)
    if not lit:  # a few windows still glowing (candles, generators)
        for _ in range(14):
            ctx.set_source_rgba(*hx("#ffb347", 0.9)); ctx.rectangle(rnd.uniform(40, W - 40), rnd.uniform(H * 0.6, H * 0.95), 18, 24); ctx.fill()


def s_city_dark(ctx, rnd, b):
    s_city_night(ctx, rnd, b, lit=False)


def s_power_lines(ctx, rnd, b):
    vgrad(ctx, [(0, "#16052e"), (0.6, "#6d1b4f"), (1, "#ff9440")]); stars(ctx, rnd, 90, y1=H * 0.5)
    hills(ctx, rnd, H * 0.82, 50, "#251030")
    xs = [W * 0.16, W * 0.62, W * 1.05]; hs = [760, 560, 420]; tops = []
    for x, h in zip(xs, hs):
        tops.append((x, tower(ctx, x, H * 0.86, h, "#120820", 12)))
    hot = any(k in (b.get("fx", "") + b.get("image", "")).lower() for k in ("spark", "glow", "current", "overheat", "surge"))
    for off in (-0.15, 0, 0.15):
        ctx.set_line_width(5); ctx.set_source_rgba(*hx("#ffd36b" if hot else "#3b2a4d", 0.95))
        for (x0, t0), (x1, t1) in zip(tops, tops[1:]):
            a = (x0 + off * 700, t0 + 90); c = (x1 + off * 500, t1 + 70)
            ctx.move_to(*a); ctx.curve_to(a[0] + 120, a[1] + 140, c[0] - 120, c[1] + 140, *c); ctx.stroke()
    if hot:
        for (x, t) in tops[:2]:
            spark(ctx, rnd, x, t + 90, 80)
        glow(ctx, W * 0.4, H * 0.45, 500, "#ffb02e", 0.3)


def _aurora(ctx, rnd):
    for k, c in enumerate(("#39ff9e", "#4dd0ff", "#c04dff")):
        for i in range(24):
            x = i * W / 23
            y = H * (0.12 + 0.06 * k) + math.sin(i * 0.6 + k) * 90
            g = cairo.LinearGradient(x, y, x, y + 700)
            col = hx(c)
            g.add_color_stop_rgba(0, col[0], col[1], col[2], 0)
            g.add_color_stop_rgba(0.2, col[0], col[1], col[2], 0.45)
            g.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
            ctx.set_source(g); ctx.rectangle(x - 30, y, 62, 700); ctx.fill()


def s_aurora_sky(ctx, rnd, b):
    vgrad(ctx, [(0, "#020a1c"), (0.7, "#0b2a3d"), (1, "#05141c")]); stars(ctx, rnd, 220, y1=H * 0.7)
    _aurora(ctx, rnd)
    hills(ctx, rnd, H * 0.78, 30, "#04121a")
    for i in range(6):  # palm trees / houses silhouettes
        x = rnd.uniform(0, W); ctx.set_source_rgba(*hx("#020a10")); ctx.rectangle(x, H * 0.74, 10, 200); ctx.fill()
        for a in range(6):
            ctx.save(); ctx.translate(x + 5, H * 0.74); ctx.rotate(a * 1.05); ctx.scale(1, 0.25); ctx.arc(60, 0, 60, 0, 2 * math.pi); ctx.restore(); ctx.fill()
    character(ctx, W * 0.5, H * 0.7, 0.9, "shocked", look=(0, -1))


def s_character(ctx, rnd, b):
    mood = b.get("mood") or ("happy" if "happy" in b.get("image", "") else "shocked")
    vgrad(ctx, [(0, "#3a0d2e"), (0.5, "#b33a2b"), (1, "#2a0a1a")])
    for i in range(7):  # neon shelves / bokeh
        glow(ctx, rnd.uniform(0, W), rnd.uniform(0, H * 0.6), rnd.uniform(80, 200), rnd.choice(["#ff4fd8", "#ffb02e", "#4dd0ff"]), 0.45)
    character(ctx, W * 0.5, H * 0.43, 1.6, mood, look=(0.3, 0))


def s_volcano(ctx, rnd, b):
    vgrad(ctx, [(0, "#1a0505"), (0.5, "#5a1408"), (1, "#ff6a1a")])
    for i in range(14):  # ash cloud
        glow(ctx, W * 0.5 + rnd.uniform(-380, 380), H * 0.25 + rnd.uniform(-200, 200), rnd.uniform(160, 300), "#3a2a2a", 0.85)
    ctx.set_source_rgba(*hx("#2a0f0a")); ctx.move_to(-50, H); ctx.line_to(W * 0.42, H * 0.5); ctx.line_to(W * 0.58, H * 0.5); ctx.line_to(W + 50, H); ctx.close_path(); ctx.fill()
    glow(ctx, W * 0.5, H * 0.5, 320, "#ffb02e", 1)
    ctx.set_line_width(26); ctx.set_source_rgba(*hx("#ff5a1f"))
    for dx in (-60, 20, 90):
        ctx.move_to(W * 0.5 + dx * 0.3, H * 0.52); ctx.curve_to(W * 0.5 + dx, H * 0.62, W * 0.5 + dx * 2.5, H * 0.75, W * 0.5 + dx * 3.5, H); ctx.stroke()
    for _ in range(30):
        spark(ctx, rnd, W * 0.5 + rnd.uniform(-250, 250), H * 0.5 - rnd.uniform(0, 500), rnd.uniform(10, 30))


def s_ocean(ctx, rnd, b):
    vgrad(ctx, [(0, "#0a1240"), (0.45, "#ff7a59"), (0.46, "#0c4a7a"), (1, "#03132a")])
    glow(ctx, W * 0.5, H * 0.45, 300, "#ffd36b", 0.8)
    for k in range(10):
        y = H * 0.48 + k * 140; ctx.set_source_rgba(*hx("#7fd3ff", 0.35)); ctx.set_line_width(8)
        ctx.move_to(0, y)
        for i in range(12):
            ctx.rel_curve_to(30, -30, 60, -30, 90, 0)
        ctx.stroke()
    if any(k in b.get("image", "").lower() for k in ("wave", "tsunami", "flood")):
        ctx.set_source_rgba(*hx("#1e7fc9")); ctx.move_to(0, H * 0.9); ctx.curve_to(W * 0.2, H * 0.2, W * 0.9, H * 0.15, W, H * 0.45); ctx.line_to(W, H); ctx.line_to(0, H); ctx.fill()
        ctx.set_source_rgba(1, 1, 1, 0.8); ctx.set_line_width(20); ctx.move_to(W * 0.25, H * 0.35); ctx.curve_to(W * 0.5, H * 0.15, W * 0.85, H * 0.2, W, H * 0.45); ctx.stroke()


def s_moon(ctx, rnd, b):
    vgrad(ctx, [(0, "#05031a"), (1, "#1e0f45")]); stars(ctx, rnd, 240)
    big = any(k in b.get("image", "").lower() for k in ("close", "huge", "fall", "giant", "near"))
    r = 520 if big else 300
    glow(ctx, W * 0.5, H * 0.4, r * 1.5, "#cfd8ff", 0.5)
    disc(ctx, W * 0.5, H * 0.4, r, "#f4f1e8", "#9a9aa8")
    for _ in range(16):
        a, d = rnd.uniform(0, 2 * math.pi), rnd.uniform(0, r * 0.8)
        ctx.set_source_rgba(0.45, 0.45, 0.52, 0.45); ctx.arc(W * 0.5 + math.cos(a) * d, H * 0.4 + math.sin(a) * d, rnd.uniform(14, r * 0.14), 0, 2 * math.pi); ctx.fill()
    hills(ctx, rnd, H * 0.86, 40, "#0b0820")


def s_ice(ctx, rnd, b):
    vgrad(ctx, [(0, "#0b1d3a"), (0.6, "#5aa7d6"), (1, "#e8f6ff")])
    for i in range(5):
        x = rnd.uniform(-100, W); w = rnd.uniform(240, 420); h = rnd.uniform(300, 700)
        ctx.set_source_rgba(*hx("#d9f3ff")); ctx.move_to(x, H); ctx.line_to(x + w * 0.3, H - h); ctx.line_to(x + w * 0.7, H - h * 0.8); ctx.line_to(x + w, H); ctx.fill()
        ctx.set_source_rgba(*hx("#8fd0f5", 0.6)); ctx.move_to(x + w * 0.3, H - h); ctx.line_to(x + w * 0.45, H); ctx.line_to(x + w * 0.2, H); ctx.fill()
    for _ in range(160):
        ctx.set_source_rgba(1, 1, 1, rnd.uniform(0.4, 0.9)); ctx.arc(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(2, 6), 0, 2 * math.pi); ctx.fill()


def s_home_dark(ctx, rnd, b):
    vgrad(ctx, [(0, "#0b0a14"), (1, "#1c1428")])
    ctx.set_source_rgba(*hx("#140f1f")); ctx.rectangle(0, H * 0.72, W, H); ctx.fill()  # table
    cx, cy = W * 0.68, H * 0.66
    glow(ctx, cx, cy - 120, 700, "#ffb347", 0.55)
    ctx.set_source_rgba(*hx("#f2e6cf")); ctx.rectangle(cx - 35, cy - 60, 70, 180); ctx.fill()  # candle
    glow(ctx, cx, cy - 100, 60, "#ffe08a", 1)
    ctx.set_source_rgba(*hx("#fff4c2")); ctx.save(); ctx.translate(cx, cy - 95); ctx.scale(1, 1.8); ctx.arc(0, 0, 16, 0, 2 * math.pi); ctx.restore(); ctx.fill()
    character(ctx, W * 0.36, H * 0.42, 1.2, b.get("mood") or "worried", hoodie="#7a3cff", look=(1, 0))


def s_asteroid(ctx, rnd, b):
    vgrad(ctx, [(0, "#05021a"), (1, "#2a0b2e")]); stars(ctx, rnd, 240)
    _earth(ctx, rnd, W * 0.5, H * 1.05, 700)
    cx, cy, r = W * 0.62, H * 0.3, 170
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for w, c in ((200, ("#ff5a1f", 0.25)), (110, ("#ffb02e", 0.5)), (40, ("#fff3a0", 0.8))):
        ctx.set_source_rgba(*hx(*c)); ctx.set_line_width(w); ctx.move_to(cx, cy); ctx.line_to(cx + 600, cy - 650); ctx.stroke()
    disc(ctx, cx, cy, r, "#8a6a55", "#3a2a22", rim="#ff9a3c", lw=10)


def s_desert(ctx, rnd, b):
    vgrad(ctx, [(0, "#ff7a2a"), (0.5, "#ffc65a"), (1, "#b8652a")])
    glow(ctx, W * 0.5, H * 0.3, 380, "#fff1a8", 1)
    hills(ctx, rnd, H * 0.62, 70, "#d98a3d"); hills(ctx, rnd, H * 0.74, 60, "#b9682c"); hills(ctx, rnd, H * 0.86, 50, "#8f4a1f")


def s_storm(ctx, rnd, b):
    vgrad(ctx, [(0, "#0c0f1f"), (0.6, "#26304d"), (1, "#0d1220")])
    for _ in range(18):
        glow(ctx, rnd.uniform(0, W), rnd.uniform(0, H * 0.4), rnd.uniform(160, 320), "#3d4766", 0.8)
    bolt(ctx, rnd, W * 0.55, H * 0.12, W * 0.4, H * 0.8)
    hills(ctx, rnd, H * 0.82, 40, "#070912")
    ctx.set_source_rgba(0.7, 0.8, 1, 0.35); ctx.set_line_width(3)
    for _ in range(200):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H); ctx.move_to(x, y); ctx.line_to(x - 12, y + 50); ctx.stroke()


def s_lab(ctx, rnd, b):
    vgrad(ctx, [(0, "#06121f"), (1, "#0c2a3a")])
    for i in range(3):  # screens
        x, y = 90 + i * 320, 300 + (i % 2) * 60
        ctx.set_source_rgba(*hx("#0f3550")); ctx.rectangle(x, y, 280, 200); ctx.fill()
        ctx.set_source_rgba(*hx("#39ff9e")); ctx.set_line_width(5); ctx.move_to(x + 10, y + 150)
        for k in range(10):
            ctx.line_to(x + 10 + k * 26, y + 150 - rnd.uniform(0, 110) * (k / 9))
        ctx.stroke()
        glow(ctx, x + 140, y + 100, 260, "#39ff9e", 0.2)
    character(ctx, W * 0.5, H * 0.62, 1.3, b.get("mood") or "shocked", hoodie="#ffffff", look=(0, -1))


DRAW = {"sun": s_sun, "earth_space": s_earth_space, "satellite": s_satellite, "radio_tower": s_radio_tower,
        "city_night": s_city_night, "city_dark": s_city_dark, "power_lines": s_power_lines, "aurora_sky": s_aurora_sky,
        "character": s_character, "volcano": s_volcano, "ocean": s_ocean, "moon": s_moon, "ice": s_ice,
        "home_dark": s_home_dark, "asteroid": s_asteroid, "desert": s_desert, "storm": s_storm, "lab": s_lab}


def draw_scene(name, beat=None, seed=1, palette=None):
    beat = beat or {}
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    DRAW.get(name, s_earth_space)(ctx, random.Random(seed), beat)
    # soft vignette for a cinematic look
    g = cairo.RadialGradient(W / 2, H * 0.45, H * 0.25, W / 2, H * 0.45, H * 0.75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0, 0.55)
    ctx.set_source(g); ctx.paint()
    surf.flush()
    im = Image.frombuffer("RGBA", (W, H), bytes(surf.get_data()), "raw", "BGRA", 0, 1).convert("RGB")
    return im
