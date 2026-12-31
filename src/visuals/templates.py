"""Parameterized animation templates. Each template draws one frame: fn(ctx, t, S) where t is seconds into
the scene and S is a Scene (params + cue timing + photos). Any topic can be rendered from these."""
import math
import os
import re

from PIL import Image, ImageDraw

from ..schema import find_cue
from .icons import icon, icon_fn
from .lib import *  # noqa

TEMPLATES = {}


def template(name):
    def deco(fn):
        TEMPLATES[name] = fn
        return fn
    return deco


class Scene:
    """Timing + assets for one scene. t=0 is the scene start; narration starts at pad."""

    def __init__(self, sc, audio, pad, slot, timer=None, photos=None, ep=None, index=0):
        self.sc, self.p, self.tpl, self.narr = sc, sc["params"], sc["template"], sc["narration"]
        self.audio, self.pad, self.slot, self.index = audio, pad, slot, index
        self.timer = timer or (lambda ci: audio * ci / max(len(self.narr), 1))
        self.photos = photos or {}
        self.ep = ep or {}
        self._times = {}

    def t_of(self, cue, i=0, n=1, lo=0.06, hi=0.82):
        ci = find_cue(self.narr, cue)
        if ci >= 0:
            return self.pad + self.timer(ci)
        f = lo if n <= 1 else lo + (hi - lo) * i / (n - 1)
        return self.pad + self.audio * f

    def times(self, items, key="cue", lo=0.06, hi=0.82):
        k = (id(items), key, lo, hi)
        if k not in self._times:
            out, prev = [], -1
            for i, it in enumerate(items):
                tt = self.t_of(it.get(key, "") if isinstance(it, dict) else "", i, len(items), lo, hi)
                if tt < prev + 0.25:
                    tt = prev + 0.25 if find_cue(self.narr, it.get(key, "") if isinstance(it, dict) else "") < 0 else max(tt, prev + 0.1)
                out.append(tt); prev = tt
            self._times[k] = out
        return self._times[k]

    def spread(self, n, lo=0.06, hi=0.82):
        return [self.pad + self.audio * (lo if n <= 1 else lo + (hi - lo) * i / (n - 1)) for i in range(n)]

    def photo(self, q):
        info = self.photos.get(q) if q else None
        return info["path"] if info and os.path.exists(info.get("path", "")) else None

    @property
    def end(self):
        return self.pad + self.audio


KEYWORD_ICONS = [("solar", "panel"), ("panel", "panel"), ("battery", "battery"), ("fuse", "fuse"), ("wire", "wire"), ("cable", "wire"),
                 ("inverter", "inverter"), ("controller", "controller"), ("meter", "meter"), ("bulb", "bulb"), ("light", "bulb"),
                 ("fridge", "fridge"), ("refrigerator", "fridge"), ("house", "house"), ("home", "house"), ("water", "drop"),
                 ("barrel", "barrel"), ("filter", "filter"), ("pipe", "pipe"), ("faucet", "faucet"), ("snow", "snow"), ("winter", "snow"),
                 ("thermo", "thermometer"), ("stove", "flame"), ("fire", "flame"), ("wood", "log"), ("wrench", "wrench"), ("socket", "wrench"),
                 ("drill", "drill"), ("saw", "saw"), ("hammer", "hammer"), ("tape", "tape"), ("level", "level"), ("shovel", "shovel"),
                 ("pencil", "pencil"), ("notebook", "pencil"), ("calculator", "calculator"), ("bill", "bill"), ("calendar", "calendar"),
                 ("bucket", "bucket"), ("seed", "seedling"), ("garden", "seedling"), ("chicken", "egg"), ("egg", "egg"), ("jar", "jar"),
                 ("can", "jar"), ("phone", "phone"), ("weld", "weld"), ("bolt", "bolt_nut"), ("screw", "bolt_nut"), ("steel", "weld"),
                 ("generator", "bolt"), ("power", "bolt"), ("plug", "plug"), ("cord", "plug")]


def guess_icon(q):
    q = (q or "").lower()
    for k, v in KEYWORD_ICONS:
        if k in q:
            return v
    return "box"


_thumbs = {}
def photo_rect(path, w, h, r=14):
    k = (path, w, h, r)
    if k in _thumbs: return _thumbs[k]
    if not path: return None
    im = cover(Image.open(path).convert("RGB"), w, h).convert("RGBA")
    mask = Image.new("L", (w, h), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    im.putalpha(mask); _thumbs[k] = pil_to_surface(im); return _thumbs[k]


def outlined(ctx, s, x, y, size, fill=P['white'], stroke=(0, 0, 0), lw=10, align='c', a=1.0):
    if a <= 0 or not s: return
    font(ctx, size); e = ctx.text_extents(s); dx = {'l': 0, 'c': -e[4] / 2, 'r': -e[4]}[align]
    ctx.push_group()
    ctx.move_to(x + dx, y); ctx.text_path(s); col(ctx, stroke); ctx.set_line_width(lw); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke_preserve(); col(ctx, fill); ctx.fill()
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a)


def photo_or(ctx, path, dark=0.36, t=0.0, slot=10.0, fallback=bg_dark):
    surf = photo_bg(path, dark)
    if surf is None:
        fallback(ctx); return False
    z = 1.0 + 0.04 * clamp(t / max(slot, 1))
    ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(z, z); ctx.translate(-W / 2, -H / 2)
    ctx.set_source_surface(surf, 0, 0); ctx.paint(); ctx.restore()
    return True


def kenburns(ctx, path, t, slot, idx=0):
    surf = photo_full(path)
    if surf is None:
        bg_outdoor(ctx); icon(ctx, "sun", 1600, 220, 110, t, True); return
    u = clamp(t / max(slot, 1)); sw, sh = surf.get_width(), surf.get_height()
    z = 1.0 + 0.06 * (u if idx % 2 == 0 else 1 - u)
    ox = (sw - W) * (u if idx % 3 == 1 else (1 - u) if idx % 3 == 2 else 0.5); oy = (sh - H) * 0.5
    ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(z, z); ctx.translate(-W / 2, -H / 2)
    ctx.set_source_surface(surf, -ox, -oy); ctx.paint(); ctx.restore()


def grad_shade(ctx, top=0.75, bottom=0.8):
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgba(0, 0, 0, 0, top); g.add_color_stop_rgba(0.35, 0, 0, 0, 0.0)
    g.add_color_stop_rgba(0.6, 0, 0, 0, 0.0); g.add_color_stop_rgba(1, 0, 0, 0, bottom)
    ctx.rectangle(0, 0, W, H); ctx.set_source(g); ctx.fill()


# ================= templates =================

@template("title_card")
def title_card(ctx, t, S):
    p = S.p
    kenburns(ctx, S.photo(p.get("photo_query")), t, S.slot, 0)
    grad_shade(ctx, 0.55, 0.85)
    u = eio(t, 0.25, 0.9)
    size = fit_size(ctx, p["title"], 104, W - 200)
    lines = wrap(ctx, p["title"], size, W - 200)
    if len(lines) > 1:
        size = fit_size(ctx, max(lines, key=len), 96, W - 200); lines = wrap(ctx, p["title"], size, W - 200)[:2]
    y0 = 720 - (len(lines) - 1) * size * 1.1 + (1 - u) * 60
    for i, l in enumerate(lines):
        outlined(ctx, l, W / 2, y0 + i * size * 1.12, size, a=u)
    if p.get("subtitle"):
        chip(ctx, p["subtitle"], W / 2, y0 + len(lines) * size * 1.12 + 30, fit_size(ctx, p["subtitle"], 48, W - 300), P['amber'], P['ink'], eio(t, 0.8, 1.3))
    tag = S.ep.get("series_tag")
    if tag: chip(ctx, tag, W / 2, 90, 34, P['ink'], P['amber'], eio(t, 0.1, 0.6), border=P['amber'])
    brand(ctx)


@template("photo")
def photo_scene(ctx, t, S):
    kenburns(ctx, S.photo(S.p.get("photo_query")), t, S.slot, S.index)
    grad_shade(ctx, 0.2, 0.7)
    if S.p.get("caption"):
        chip(ctx, S.p["caption"], W / 2, 960, fit_size(ctx, S.p["caption"], 50, W - 300), P['white'], P['ink'], eio(t, 0.4, 0.9))
    brand(ctx)


@template("three_ways_map")
def three_ways_map(ctx, t, S):
    p = S.p; ways = p["ways"]; ts = S.times(ways)
    bg_paper(ctx)
    title_bar(ctx, "THREE WAYS", t)
    gx, gy, gr = 420, 590, 165
    pop_draw(ctx, t, 0.15, gx, gy, lambda: (circle(ctx, gx, gy, gr, P['amber'], P['ink'], 6),
                                             text_box(ctx, p["goal"].upper(), gx, gy - 10, 270, 46, P['ink'], 'c', 1, 3)))
    cw, ch = 780, 250
    for i, w in enumerate(ways):
        cy = 170 + i * 290 + ch / 2; cx0 = 1060
        ta = ts[i] - 0.5
        pts = bez((gx + gr * 0.9, gy + (i - 1) * 90), (760, gy + (i - 1) * 90), (840, cy), (cx0, cy), 1.0)
        prog = eio(t, ta, ta + 0.55)
        if prog > 0:
            pp = partial_poly(pts, prog)
            line(ctx, pp, P['ink'], 14); line(ctx, pp, [P['amber'], P['blue_l'], P['green']][i], 8)
        if prog >= 1:
            for k in range(3):
                f = ((t * 0.5) + k / 3) % 1; x, y = point_at(pts, f); circle(ctx, x, y, 7, P['white'], P['ink'], 2)
        def card(i=i, w=w, cy=cy):
            y0 = cy - ch / 2
            box(ctx, cx0, y0, cw, ch, P['white'], r=24, lw=5)
            ph = photo_rect(S.photo(w.get("photo_query")), 300, ch - 30)
            if ph: paint_surface(ctx, ph, cx0 + 15, y0 + 15)
            else:
                box(ctx, cx0 + 15, y0 + 15, 300, ch - 30, P['paper2'], r=14, stroke=None); icon(ctx, guess_icon(w["name"] + " " + w.get("photo_query", "")), cx0 + 165, cy, 80)
            text(ctx, f"WAY {i + 1}", cx0 + 345, y0 + 58, 30, P['amber_d'])
            text_box(ctx, w["name"], cx0 + 345, y0 + 108, cw - 370, 40, P['ink'], 'l', 1, 2)
            if w.get("cost"): chip(ctx, w["cost"], cx0 + 345, y0 + ch - 42, 32, P['amber'], P['ink'], 1, 'l')
        pop_draw(ctx, t, ta + 0.4, cx0 + cw / 2, cy, card)
    brand(ctx)


@template("chapter_card")
def chapter_card(ctx, t, S):
    p = S.p
    photo_or(ctx, S.photo(p.get("photo_query")), 0.40, t, S.slot)
    if p.get("label"): kicker(ctx, p["label"], 250, eio(t, 0.1, 0.5))
    u = eio(t, 0.3, 0.9)
    size = fit_size(ctx, p["title"], 112, W - 160)
    outlined(ctx, p["title"], W / 2, 480 + (1 - u) * 50, size, lw=8, a=u)
    stats = p.get("stats") or []
    ts = S.spread(len(stats), 0.15, 0.7) if stats else []
    widths = [twidth(ctx, s, 48) + 44 for s in stats]
    total = sum(widths) + 30 * max(len(stats) - 1, 0)
    x = (W - total) / 2
    for s, wdt, ta in zip(stats, widths, ts):
        cx = x + wdt / 2
        pop_draw(ctx, t, ta, cx, 640, lambda s=s, cx=cx: chip(ctx, s, cx, 640, 48, P['amber'], P['ink']))
        x += wdt + 30
    brand(ctx)


@template("parts_grid")
def parts_grid(ctx, t, S):
    p = S.p; items = p["items"]; n = len(items); ts = S.times(items, lo=0.05, hi=0.8)
    photo_or(ctx, S.photo(items[0]["photo_query"]), 0.30, 0, S.slot)
    kicker(ctx, p["title"].upper(), 40)
    if n <= 3: cw, ch, top, per = 540, 420, 260, 3
    elif n <= 6: cw, ch, top, per = 540, 370, 165, 3
    else: cw, ch, top, per = 410, 350, 175, 4
    rows = [list(range(i, min(i + per, n))) for i in range(0, n, per)]
    slots = []
    for r, idx in enumerate(rows):
        x0 = (W - len(idx) * cw - (len(idx) - 1) * 40) / 2
        for k, _ in enumerate(idx): slots.append((x0 + k * (cw + 40), top + r * (ch + 36)))
    for it, (x, y), ta in zip(items, slots, ts):
        ta -= 0.15
        u = seg(t, ta, ta + 0.45)
        if u < 1:
            rrect(ctx, x, y, cw, ch, 18); fs(ctx, (1, 1, 1), None, 3, 0.06)
            rrect(ctx, x, y, cw, ch, 18); col(ctx, (1, 1, 1), 0.45); ctx.set_line_width(3); ctx.set_dash([16, 12]); ctx.stroke(); ctx.set_dash([])
        if u > 0:
            surf = photo_card(S.photo(it["photo_query"]), it["label"], cw, ch, icon_fn(guess_icon(it["label"] + " " + it["photo_query"])))
            paint_surface(ctx, surf, x, y, 0.6 + 0.4 * back(u), ease(min(u * 1.6, 1)))
            hl = 1 - seg(t, ta + 0.45, ta + 1.4)
            if hl > 0 and t >= ta: rrect(ctx, x - 6, y - 6, cw + 12, ch + 12, 22); fs(ctx, None, P['amber'], 8, hl)
    cnt = sum(1 for ta in ts if t >= ta - 0.15)
    text(ctx, f"{cnt} / {n}", 1830, 1030, 40, P['amber'], 'r')
    if p.get("foot") and t > S.pad + S.audio * 0.85:
        chip(ctx, p["foot"], W / 2, 1018, 34, P['amber'], P['ink'], eio(t, S.pad + S.audio * 0.85, S.pad + S.audio * 0.85 + 0.5))
    else:
        brand(ctx)


@template("step_sequence")
def step_sequence(ctx, t, S):
    p = S.p; steps = p["steps"]; n = len(steps); ts = S.times(steps, lo=0.04, hi=0.78)
    bg_paper(ctx)
    title_bar(ctx, p["title"], t)
    cur = 0
    for i, ta in enumerate(ts):
        if t >= ta - 0.2: cur = i
    # ---- stage (left) ----
    sx, sy, sw, sh = 60, 180, 1120, 790
    box(ctx, sx, sy, sw, sh, P['white'], r=30, lw=5)
    for i in (cur - 1, cur):
        if i < 0: continue
        since = t - (ts[cur] - 0.2)
        if i == cur:
            off = (1 - eio(since, 0, 0.45)) * 160; a = eio(since, 0, 0.35) if cur > 0 or t >= ts[0] - 0.2 else 0.35
        else:
            off = -eio(since, 0, 0.4) * 160; a = 1 - eio(since, 0, 0.3)
        if a <= 0: continue
        st = steps[i]
        ctx.save(); ctx.rectangle(sx, sy, sw, sh); ctx.clip(); ctx.translate(off, 0)
        ctx.push_group()
        circle(ctx, sx + 110, sy + 105, 50, P['amber'], P['ink'], 5)
        text(ctx, str(i + 1), sx + 110, sy + 126, 58, P['ink'], 'c')
        text(ctx, f"STEP {i + 1} OF {n}", sx + 185, sy + 92, 30, P['amber_d'])
        text_box(ctx, st["title"], sx + 185, sy + 140, sw - 230, 50, P['ink'], 'l', 1, 1)
        circle(ctx, sx + sw / 2, sy + 410, 215, P['paper'], None)
        icon(ctx, st["icon"], sx + sw / 2, sy + 410, 185, t, True)
        text_box(ctx, st.get("detail", ""), sx + sw / 2, sy + 700, sw - 120, 42, P['ink'], 'c', 1, 2, bold=False)
        ctx.pop_group_to_source(); ctx.paint_with_alpha(a); ctx.restore()
    # ---- step list (right) ----
    lx, ly = 1230, 190
    rh = min(132, (800 - 10) / n)
    for i, st in enumerate(steps):
        y = ly + i * rh; ta = ts[i] - 0.2
        def row(i=i, st=st, y=y):
            active = i == cur
            box(ctx, lx, y, 630, rh - 22, P['amber'] if active else P['white'], r=20, lw=4)
            if i < cur: check(ctx, lx + 48, y + (rh - 22) / 2, 28)
            else:
                circle(ctx, lx + 48, y + (rh - 22) / 2, 28, P['white'] if active else P['paper2'], P['ink'], 4)
                text(ctx, str(i + 1), lx + 48, y + (rh - 22) / 2 + 12, 32, P['ink'], 'c')
            sz = fit_size(ctx, st["title"], 36 if rh > 110 else 30, 520)
            text(ctx, st["title"], lx + 92, y + (rh - 22) / 2 + sz * 0.36, sz, P['ink'])
        if t >= ta:
            pop_draw(ctx, t, ta, lx + 315, y + rh / 2, row, 0.4)
        else:
            rrect(ctx, lx, y, 630, rh - 22, 20); col(ctx, P['ink'], 0.25); ctx.set_line_width(3); ctx.set_dash([12, 10]); ctx.stroke(); ctx.set_dash([])
        if i < n - 1 and t >= ts[i + 1] - 0.6:
            yy = y + rh - 22; a = eio(t, ts[i + 1] - 0.6, ts[i + 1] - 0.2)
            arrow(ctx, lx + 48, yy + 1, lx + 48, yy + 22, P['ink'], 5, 14, a)
    brand(ctx)


@template("flow_diagram")
def flow_diagram(ctx, t, S):
    p = S.p; nodes = p["nodes"]; n = len(nodes); ts = S.times(nodes, lo=0.05, hi=0.8)
    kind = p.get("kind", "generic"); fc = FLOW_COL.get(kind, P['blue_l'])
    bg_paper(ctx)
    title_bar(ctx, p["title"], t)
    r = 120 if n <= 4 else (100 if n == 5 else 88)
    x0, x1, y = 230, W - 230, 560
    xs = [x0 + (x1 - x0) * (i / (n - 1)) for i in range(n)]
    for i in range(n - 1):
        a0, a1 = xs[i] + r + 6, xs[i + 1] - r - 6
        prog = eio(t, ts[i + 1] - 0.7, ts[i + 1] - 0.1)
        if prog <= 0: continue
        xe = lerp(a0, a1, prog)
        if kind == "water":
            line(ctx, [(a0, y), (xe, y)], P['ink'], 40); line(ctx, [(a0, y), (xe, y)], P['water'], 30)
            line(ctx, [(a0, y), (xe, y)], P['water_l'], 8, 0.9, dash=[26, 30], off=-t * 260)
        elif kind == "air":
            for k in (-16, 0, 16):
                pts = [(x, y + k + 8 * math.sin((x - t * 300) / 40)) for x in range(int(a0), int(xe) + 1, 8)]
                if len(pts) > 1: line(ctx, pts, fc, 5)
        else:
            line(ctx, [(a0, y), (xe, y)], P['ink'], 22); line(ctx, [(a0, y), (xe, y)], fc, 14)
            if prog >= 1:
                L = a1 - a0
                for k in range(int(L // 70) + 1):
                    x = a0 + ((t * 180 + k * 70) % L)
                    if kind == "money": text(ctx, "$", x, y + 12, 32, P['white'], 'c')
                    elif kind == "generic": poly(ctx, [(x - 8, y - 12), (x + 10, y), (x - 8, y + 12)], P['white'], None)
                    else: circle(ctx, x, y, 7, P['white'], None)
        if prog >= 1: poly(ctx, [(a1 + 4, y), (a1 - 22, y - 22), (a1 - 22, y + 22)], P['ink'], None)
    active = max([i for i, ta in enumerate(ts) if t >= ta] or [0])
    for i, nd in enumerate(nodes):
        def node(i=i, nd=nd):
            circle(ctx, xs[i], y, r, P['white'], P['ink'], 6)
            if i == active and t >= ts[i]: circle(ctx, xs[i], y, r + 10 + 6 * math.sin(t * 5), None, fc, 6)
            icon(ctx, nd["icon"], xs[i], y, r * 0.62, t, i == active)
            sz = fit_size(ctx, nd["label"], 40, (x1 - x0) / max(n - 1, 1) - 20)
            text(ctx, nd["label"], xs[i], y + r + 62, sz, P['ink'], 'c')
            if nd.get("note"): chip(ctx, nd["note"], xs[i], y - r - 48, fit_size(ctx, nd["note"], 32, 260), P['amber'], P['ink'])
        pop_draw(ctx, t, ts[i] - 0.1, xs[i], y, node)
    brand(ctx)


def _parse_num(s):
    m = re.search(r"-?\d[\d,]*\.?\d*", s or "")
    if not m: return None
    try: return float(m.group(0).replace(",", "")), m.start(), m.end()
    except ValueError: return None


def _count_text(display, u):
    pn = _parse_num(display)
    if not pn or u >= 1: return display
    v, a, b = pn; dec = len(display[a:b].split(".")[1]) if "." in display[a:b] else 0
    cur = v * u
    s = f"{cur:,.{dec}f}" if "," in display[a:b] or v >= 1000 else f"{cur:.{dec}f}"
    return display[:a] + s + display[b:]


@template("bar_compare")
def bar_compare(ctx, t, S):
    p = S.p; bars = p["bars"]; n = len(bars); ts = S.times(bars, lo=0.08, hi=0.75)
    bg_paper(ctx)
    title_bar(ctx, p["title"], t)
    vmax = max(b["value"] for b in bars) or 1
    top, bot = 230, 900; rh = (bot - top) / n; bh = min(100, rh * 0.62)
    lx, bx0, bx1 = 560, 600, 1560
    for i, b in enumerate(bars):
        y = top + i * rh + (rh - bh) / 2; ta = ts[i]
        a = eio(t, ta - 0.3, ta)
        sz = fit_size(ctx, b["label"], 44, lx - 100)
        text(ctx, b["label"], lx, y + bh / 2 + sz * 0.36, sz, P['ink'], 'r', a)
        u = eio(t, ta, ta + 0.9)
        w = (bx1 - bx0) * b["value"] / vmax * u
        hl = p.get("highlight") == i
        box(ctx, bx0, y, bx1 - bx0, bh, P['paper2'], r=bh / 2, stroke=None, a=a)
        if w > 4: box(ctx, bx0, y, max(w, bh), bh, P['amber'] if hl else P['blue_l'], r=bh / 2, lw=4)
        if u > 0:
            text(ctx, _count_text(b["display"], u), bx0 + max(w, bh) + 24, y + bh / 2 + 16, 44, P['ink'], 'l')
        if hl and u >= 1: icon(ctx, "check", bx0 - 0 + max(w, bh) - bh / 2, y + bh / 2, bh * 0.38)
    if p.get("note"): text(ctx, p["note"], W / 2, 975, 30, P['metal_d'], 'c', eio(t, S.end - 1.5, S.end - 1))
    brand(ctx)


@template("calculation")
def calculation(ctx, t, S):
    p = S.p; lines = p["lines"]; res = p["result"]
    items = lines + [res]; ts = S.times(items, lo=0.08, hi=0.8)
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, 0.17, 0.27, 0.24); g.add_color_stop_rgb(1, 0.11, 0.19, 0.17)
    ctx.rectangle(0, 0, W, H); ctx.set_source(g); ctx.fill()
    box(ctx, 30, 30, W - 60, H - 60, None, r=20, stroke=P['wood'], lw=16)
    title_bar(ctx, p["title"], t, y=70)
    icon(ctx, "calculator", 1700, 300, 90, t, True)
    for i, ln in enumerate(lines):
        ta = ts[i]; u = seg(t, ta - 0.1, ta + 0.6)
        if u <= 0: continue
        s = ln["text"]; k = max(1, int(round(len(s) * u)))
        sz = fit_size(ctx, s, 70, 1300)
        text(ctx, s[:k], 200, 330 + i * 125, sz, P['white'], 'l', bold=True)
        if u < 1: box(ctx, 200 + twidth(ctx, s[:k], sz) + 8, 330 + i * 125 - sz * 0.8, 6, sz * 0.9, P['white'], stroke=None)
    ta = ts[-1]
    if t >= ta - 0.2:
        u = seg(t, ta, ta + 1.3)
        v = res["value"] * ease(u)
        num = f"{v:,.0f}" if abs(res["value"]) >= 100 or float(res["value"]).is_integer() else f"{v:,.1f}"
        unit = res.get('unit', '') or ''
        s = f"{res.get('prefix', '')}{num}{'' if unit[:1] in '°%' else ' '}{unit}".strip()
        def r():
            w = max(twidth(ctx, s, 96) + 120, twidth(ctx, res["label"], 40) + 120, 700)
            box(ctx, (W - w) / 2, 790, w, 210, P['amber'], r=30, lw=6)
            text(ctx, res["label"].upper(), W / 2, 845, 36, P['ink'], 'c')
            text(ctx, "≈ " + s, W / 2, 960, 96, P['ink'], 'c')
        pop_draw(ctx, t, ta - 0.2, W / 2, 890, r)
    brand(ctx)


@template("cut_list")
def cut_list(ctx, t, S):
    p = S.p; pcs = p["pieces"]; ts = S.times(pcs, lo=0.1, hi=0.78); unit = p["unit"]
    bg_paper(ctx)
    title_bar(ctx, p["title"], t)
    if p.get("material"): chip(ctx, p["material"], 100, 200, 30, P['white'], P['ink'], eio(t, 0.3, 0.8), 'l')
    stock = p["stock_length"]; bx0, bx1, by, bh = 120, 1800, 330, 74
    sc = (bx1 - bx0) / stock
    box(ctx, bx0, by, bx1 - bx0, bh, P['metal'], r=6, lw=5)
    line(ctx, [(bx0 + 6, by + 16), (bx1 - 6, by + 16)], P['white'], 5, 0.7)
    fmt = lambda v: (f"{v:g}" if v < 1000 else f"{v:,.0f}") + f" {unit}"
    ua = eio(t, 0.4, 0.9); dy = by + bh + 40
    if ua > 0:
        line(ctx, [(bx0, dy), (bx1, dy)], P['metal_d'], 3, ua)
        for xx, d in ((bx0, 1), (bx1, -1)): poly(ctx, [(xx, dy), (xx + d * 16, dy - 9), (xx + d * 16, dy + 9)], P['metal_d'], None, a=ua)
        text(ctx, f"Stock: {fmt(stock)}" + (f" ({stock / 12:g} ft)" if unit == "in" and stock >= 48 else ""), W / 2, dy + 44, 30, P['metal_d'], 'c', ua)
    x = bx0; colors = [P['amber'], P['blue_l'], P['green'], P['red_l'], P['water'], P['wood']]
    for i, pc in enumerate(pcs):
        for q in range(pc["qty"]):
            w = pc["length"] * sc; ta = ts[i] + q * 0.3
            u = eio(t, ta, ta + 0.5)
            if u > 0:
                box(ctx, x, by, w, bh, colors[i % len(colors)], lw=4, a=u)
                if w > 60: text(ctx, pc["label"][:max(3, int(w / 20))], x + w / 2, by + bh / 2 + 12, 30 if w > 150 else 22, P['ink'], 'c', u)
                line(ctx, [(x + w, by - 18), (x + w, by + bh + 18)], P['red'], 5, u)
                if q == 0: dim_h(ctx, x, x + w, by - 46, fmt(pc["length"]), u, 26)
            if ta <= t < ta + 0.6:
                icon(ctx, "saw", x + w, by - 70, 60, t, True)
            x += w
    if x < bx1 - 2 and t > ts[-1] + 0.8:
        ctx.save(); ctx.rectangle(x, by, bx1 - x, bh); ctx.clip()
        for k in range(int(x) - 80, int(bx1), 18): line(ctx, [(k, by + bh), (k + 60, by)], P['metal_d'], 3, 0.6)
        ctx.restore()
        if bx1 - x > 140: text(ctx, "offcut", (x + bx1) / 2, by + bh + 30, 26, P['metal_d'], 'c')
    # table
    tx, ty = 300, 600
    box(ctx, tx - 40, ty - 70, 1400, 100 + 80 * len(pcs), P['white'], r=24, lw=4, a=eio(t, 0.5, 1))
    text(ctx, "QTY", tx, ty - 12, 30, P['amber_d'], a=eio(t, 0.5, 1)); text(ctx, "PIECE", tx + 180, ty - 12, 30, P['amber_d'], a=eio(t, 0.5, 1))
    text(ctx, "LENGTH", tx + 1000, ty - 12, 30, P['amber_d'], a=eio(t, 0.5, 1))
    for i, pc in enumerate(pcs):
        a = eio(t, ts[i], ts[i] + 0.4); y = ty + 64 + i * 80
        box(ctx, tx - 10, y - 34, 26, 26, colors[i % len(colors)], r=4, lw=3, a=a)
        text(ctx, f"{pc['qty']} ×", tx + 40, y, 40, P['ink'], a=a)
        text(ctx, pc["label"], tx + 180, y, 40, P['ink'], a=a)
        text(ctx, fmt(pc["length"]), tx + 1000, y, 40, P['ink'], a=a)
    if p.get("note"): chip(ctx, p["note"], W / 2, 1010, fit_size(ctx, p["note"], 32, W - 500), P['amber'], P['ink'], eio(t, S.end - 2, S.end - 1.4))
    else: brand(ctx)


def _blueprint(ctx):
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, 0.13, 0.33, 0.58); g.add_color_stop_rgb(1, 0.09, 0.24, 0.45)
    ctx.rectangle(0, 0, W, H); ctx.set_source(g); ctx.fill()
    for x in range(0, W, 40): line(ctx, [(x, 0), (x, H)], P['white'], 1, 0.10 if x % 200 else 0.2)
    for y in range(0, H, 40): line(ctx, [(0, y), (W, y)], P['white'], 1, 0.10 if y % 200 else 0.2)


@template("frame_diagram")
def frame_diagram(ctx, t, S):
    p = S.p; labels = p.get("labels") or []; ts = S.times(labels, lo=0.2, hi=0.85) if labels else []
    _blueprint(ctx)
    title_bar(ctx, p["title"], t)
    unit = p.get("unit", "in"); WH = P['white']; AM = P['amber']
    fmt = lambda v: f"{v:g} {unit}"
    cx, cy, maxw, maxh = 700, 600, 1000, 560
    draw = eio(t, 0.3, min(2.6, S.pad + S.audio * 0.3))
    da = eio(t, min(2.6, S.pad + S.audio * 0.3), min(3.2, S.pad + S.audio * 0.35) + 0.3)
    if p["shape"] == "tilt":
        ang = math.radians(p["angle"]) if p.get("angle") else math.atan2(p["height"], p["width"])
        bw = maxw; bh = bw * math.tan(ang)
        if bh > maxh: bh = maxh; bw = bh / math.tan(ang)
        x0, y0 = cx - bw / 2, cy + bh / 2
        line(ctx, [(x0 - 120, y0 + 6), (x0 + bw + 120, y0 + 6)], WH, 3, 0.6, dash=[10, 10])
        pts = [(x0, y0), (x0 + bw, y0), (x0 + bw, y0 - bh), (x0, y0)]
        line(ctx, partial_poly(pts, draw), WH, 8)
        if draw >= 1:
            # panel on the hypotenuse
            dx, dy = math.cos(ang), -math.sin(ang); nx, ny = math.sin(ang), math.cos(ang)
            L = math.hypot(bw, bh); a = da
            poly(ctx, [(x0 - nx * 10, y0 - ny * 10), (x0 + dx * L - nx * 10, y0 + dy * L - ny * 10),
                       (x0 + dx * L - nx * 40, y0 + dy * L - ny * 40), (x0 - nx * 40, y0 - ny * 40)], P['blue_l'], WH, 4, a)
            ctx.new_sub_path(); ctx.arc_negative(x0, y0, 150, 0, -ang); fs(ctx, None, AM, 5, a)
            text(ctx, f"{math.degrees(ang):.0f}°", x0 + 190, y0 - 40, 44, AM, 'l', a)
            dim_h(ctx, x0, x0 + bw, y0 + 70, fmt(p["width"]), a, 30, AM)
            dim_v(ctx, x0 + bw + 60, y0 - bh, y0, fmt(p["height"]), a, 30, 'r', AM)
            icon(ctx, "sun", x0 - 40, y0 - bh - 40, 70, t, True, a)
    elif p["shape"] == "box":
        d = (p.get("depth") or p["width"] * 0.5)
        s = min(maxw / (p["width"] + d * 0.6), maxh / (p["height"] + d * 0.4))
        bw, bh, dd = p["width"] * s, p["height"] * s, d * s
        ox, oy = dd * 0.6, -dd * 0.4
        x0, y0 = cx - (bw + ox) / 2, cy + (bh - oy) / 2
        front = [(x0, y0), (x0 + bw, y0), (x0 + bw, y0 - bh), (x0, y0 - bh), (x0, y0)]
        line(ctx, partial_poly(front, draw), WH, 7)
        if draw >= 1:
            for (ax, ay) in [(x0, y0 - bh), (x0 + bw, y0 - bh), (x0 + bw, y0)]:
                line(ctx, [(ax, ay), (ax + ox * da, ay + oy * da)], WH, 6)
            line(ctx, [(x0 + ox, y0 - bh + oy), (x0 + bw + ox, y0 - bh + oy), (x0 + bw + ox, y0 + oy)], WH, 6, da)
            dim_h(ctx, x0, x0 + bw, y0 + 60, fmt(p["width"]), da, 30, AM)
            dim_v(ctx, x0 - 50, y0 - bh, y0, fmt(p["height"]), da, 30, 'l', AM)
            text(ctx, f"depth {fmt(d)}", x0 + bw + ox / 2 + 20, y0 + oy / 2, 30, AM, 'l', da)
    else:
        s = min(maxw / p["width"], maxh / p["height"]); bw, bh = p["width"] * s, p["height"] * s
        x0, y0 = cx - bw / 2, cy - bh / 2
        line(ctx, partial_poly([(x0, y0 + bh), (x0 + bw, y0 + bh), (x0 + bw, y0), (x0, y0), (x0, y0 + bh)], draw), WH, 8)
        if draw >= 1:
            ctx.save(); ctx.rectangle(x0, y0, bw, bh); ctx.clip()
            for k in range(-int(bh), int(bw), 30): line(ctx, [(x0 + k, y0 + bh), (x0 + k + bh, y0)], WH, 1.5, 0.25 * da)
            ctx.restore()
            dim_h(ctx, x0, x0 + bw, y0 + bh + 60, fmt(p["width"]), da, 30, AM)
            dim_v(ctx, x0 + bw + 50, y0, y0 + bh, fmt(p["height"]), da, 30, 'r', AM)
    # callouts
    for i, (lb, ta) in enumerate(zip(labels, ts)):
        y = 260 + i * 150
        def c(i=i, lb=lb, y=y):
            box(ctx, 1350, y, 520, 120, P['white'], r=20, lw=4)
            circle(ctx, 1400, y + 60, 30, AM, P['ink'], 4); text(ctx, str(i + 1), 1400, y + 72, 32, P['ink'], 'c')
            text_box(ctx, lb["text"], 1450, y + 52, 400, 34, P['ink'], 'l', 1, 2)
        pop_draw(ctx, t, ta, 1610, y + 60, c)
    brand(ctx)


@template("timeline")
def timeline(ctx, t, S):
    p = S.p; ev = p["events"]; n = len(ev); ts = S.times(ev, lo=0.08, hi=0.82)
    bg_paper(ctx)
    title_bar(ctx, p["title"], t)
    x0, x1, y = 180, W - 180, 580
    prog = eio(t, 0.2, max(ts[-1], 1.0))
    line(ctx, [(x0, y), (lerp(x0, x1, prog), y)], P['ink'], 14)
    line(ctx, [(x0, y), (lerp(x0, x1, prog), y)], P['amber'], 8)
    xs = [x0 + (x1 - x0) * (i + 0.5) / n for i in range(n)]
    cur = max([i for i, ta in enumerate(ts) if t >= ta] or [-1])
    for i, e in enumerate(ev):
        up = i % 2 == 0
        def m(i=i, e=e, up=up):
            circle(ctx, xs[i], y, 30, P['amber'] if i == cur else P['white'], P['ink'], 6)
            chip(ctx, e["when"], xs[i], y + (-90 if up else 90), 36, P['ink'], P['white'], border=P['ink'])
            line(ctx, [(xs[i], y + (-40 if up else 40)), (xs[i], y + (-64 if up else 64))], P['ink'], 4)
            maxw = (x1 - x0) / n * 1.7
            text_box(ctx, e["label"], xs[i], y + (-180 if up else 190), maxw, 40, P['ink'], 'c', 1, 2)
        pop_draw(ctx, t, ts[i], xs[i], y, m)
        if i == cur: circle(ctx, xs[i], y, 40 + 8 * math.sin(t * 5), None, P['amber'], 5)
    brand(ctx)


@template("checklist")
def checklist(ctx, t, S):
    p = S.p; items = p["items"]; n = len(items); ts = S.times(items, lo=0.05, hi=0.8)
    safety = p.get("style") == "safety"
    bg_paper(ctx, grid=False)
    if safety:
        for k in range(0, W + 200, 80): poly(ctx, [(k, 0), (k + 40, 0), (k - 60, 22), (k - 100, 22)], P['amber'], None)
        box(ctx, 0, 0, W, 22, None, stroke=None)
    title_bar(ctx, p["title"], t, y=50)
    circle(ctx, 320, 590, 210, P['red_l'] if safety else P['green_l'], None)
    icon(ctx, "shield" if safety else "check", 320, 590, 165, t, True)
    rh = min(140, 800 / n); top = max(190, 590 - n * rh / 2)
    cur = max([i for i, ta in enumerate(ts) if t >= ta] or [-1])
    for i, it in enumerate(items):
        y = top + i * rh; ta = ts[i]
        u = eio(t, ta - 0.1, ta + 0.35)
        if u <= 0: continue
        ctx.save(); ctx.translate((1 - u) * 200, 0); ctx.push_group()
        box(ctx, 620, y, 1240, rh - 18, P['white'] if i != cur else hexc('#FFF4D6'), r=22, lw=4)
        mk = {"do": check, "dont": xmark, "warn": warnmark}[it["kind"]]
        mk(ctx, 680, y + (rh - 18) / 2, 32)
        text_box(ctx, it["text"], 740, y + (rh - 18) / 2 + (12 if twidth(ctx, it["text"], 40) < 1080 else -10), 1090, 40, P['ink'], 'l', 1, 2)
        ctx.pop_group_to_source(); ctx.paint_with_alpha(u); ctx.restore()
    brand(ctx)


@template("pros_cons")
def pros_cons(ctx, t, S):
    p = S.p
    photo_or(ctx, S.photo(p.get("photo_query")), 0.30, t, S.slot)
    kicker(ctx, p["title"].upper(), 60)
    tp = S.spread(len(p["pros"]), 0.04, 0.42); tc = S.spread(len(p["cons"]), 0.5, 0.88)
    for k, (head, c, items, ts, mk) in enumerate([("THE GOOD", P['green'], p["pros"], tp, check), ("NOT SO GOOD", P['red'], p["cons"], tc, xmark)]):
        x0 = 110 + k * 870
        rrect(ctx, x0, 200, 830, 700, 28); col(ctx, (0, 0, 0), 0.5); ctx.fill()
        text(ctx, head, x0 + 50, 290, 60, hexc('#8CDC78') if k == 0 else hexc('#FF826E'))
        for i, (it, ta) in enumerate(zip(items, ts)):
            y = 390 + i * 128
            def row(it=it, y=y, mk=mk, x0=x0):
                mk(ctx, x0 + 75, y, 34)
                text_box(ctx, it, x0 + 135, y + 16 if twidth(ctx, it, 46) < 650 else y - 8, 660, 46, P['white'], 'l', 1, 2)
            pop_draw(ctx, t, ta, x0 + 415, y, row)
    brand(ctx)


@template("comparison_table")
def comparison_table(ctx, t, S):
    p = S.p; cols = p["columns"]; rows = p["rows"]; ts = S.spread(len(rows), 0.08, 0.7)
    bg_dark(ctx)
    kicker(ctx, "THE 3 WAYS COMPARED", 40)
    nc = len(cols); first = 440; rest = (1780 - first) / max(nc - 1, 1)
    xs = [70] + [70 + first + i * rest for i in range(nc - 1)]
    box(ctx, 50, 150, 1820, 790, P['white'], r=28, stroke=None, a=0.07)
    for x, h in zip(xs, cols): text(ctx, h.upper(), x + 24, 215, fit_size(ctx, h.upper(), 34, (first if x == 70 else rest) - 40), P['amber'])
    for ri, r in enumerate(rows):
        y = 270 + ri * 220; a = eio(t, ts[ri], ts[ri] + 0.45)
        if a <= 0: continue
        ctx.save(); ctx.translate((1 - a) * 80, 0)
        circle(ctx, xs[0] + 50, y + 70, 34, [P['amber'], P['blue_l'], P['green']][ri], P['ink'], 4, a)
        text(ctx, str(ri + 1), xs[0] + 50, y + 83, 36, P['ink'], 'c', a)
        text_box(ctx, r["name"], xs[0] + 100, y + 62, first - 120, 44, P['white'], 'l', a, 2)
        for ci, v in enumerate(r["values"]):
            text_box(ctx, v, xs[ci + 1] + 24, y + 62, rest - 40, 40, P['white'], 'l', a, 2, bold=False)
        if ri < 2: line(ctx, [(80, y + 190), (1840, y + 190)], P['white'], 2, 0.25 * a)
        ctx.restore()
    if p.get("note"): text(ctx, p["note"], W / 2, 1000, fit_size(ctx, p["note"], 34, W - 200), hexc('#E1E1E1'), 'c', eio(t, ts[-1] + 0.5, ts[-1] + 1))


@template("which_to_pick")
def which_to_pick(ctx, t, S):
    p = S.p; rows = p["rows"]; ts = S.spread(len(rows), 0.05, 0.7)
    bg_dark(ctx)
    kicker(ctx, "WHICH ONE SHOULD YOU PICK?", 60)
    colors = [P['amber'], hexc('#78BEF0'), hexc('#8CDC78')]
    for i, (r, ta) in enumerate(zip(rows, ts)):
        y = 220 + i * 215
        def row(r=r, y=y, i=i):
            rrect(ctx, 150, y, 1620, 180, 26); col(ctx, (0, 0, 0), 0.45); ctx.fill()
            box(ctx, 150, y, 18, 180, colors[i], stroke=None)
            text(ctx, r["if"], 210, y + 72, fit_size(ctx, r["if"], 48, 1500), P['white'])
            text(ctx, "→  " + r["pick"], 210, y + 145, fit_size(ctx, "→  " + r["pick"], 54, 1500), colors[i])
        pop_draw(ctx, t, ta, W / 2, y + 90, row)
    if p.get("footer"): text(ctx, p["footer"], W / 2, 930, fit_size(ctx, p["footer"], 50, W - 200), P['amber'], 'c', eio(t, ts[-1] + 0.8, ts[-1] + 1.3))
    brand(ctx)


@template("end_card")
def end_card(ctx, t, S):
    p = S.p
    bg_dark(ctx)
    for k in range(40):
        x = (k * 397 + t * 20 * (1 + k % 3)) % W; y = (k * 211 - t * 15 * (1 + k % 2)) % H
        circle(ctx, x, y, 3 + k % 4, P['amber'], None, a=0.18)
    outlined(ctx, "Thanks for watching!", W / 2, 180, 86, lw=8, a=eio(t, 0.2, 0.7))
    pulse = 1 + 0.05 * math.sin(t * 5) * eio(t, 1, 1.5)
    def sub():
        ctx.save(); ctx.translate(W / 2, 330); ctx.scale(pulse, pulse); ctx.translate(-W / 2, -330)
        w = twidth(ctx, "SUBSCRIBE", 72) + 120
        box(ctx, (W - w) / 2, 265, w, 130, (0.8, 0, 0), r=24, stroke=None); text(ctx, "SUBSCRIBE", W / 2, 355, 72, P['white'], 'c')
        ctx.restore()
    pop_draw(ctx, t, 0.6, W / 2, 330, sub)
    text(ctx, "to Off-Grid Basics", W / 2, 470, 52, hexc('#E1E1E1'), 'c', eio(t, 0.9, 1.4))
    def nxt():
        rrect(ctx, 220, 560, 1480, 380, 28); col(ctx, (0, 0, 0), 0.45); ctx.fill()
        rrect(ctx, 220, 560, 1480, 380, 28); fs(ctx, None, P['amber'], 4)
        series = S.ep.get("series_name", "")
        text(ctx, (f"NEXT ON {series.upper()}" if series else "NEXT TIME"), W / 2, 640, fit_size(ctx, f"NEXT ON {series.upper()}", 42, 1400), P['amber'], 'c')
        text(ctx, p.get("next_title", ""), W / 2, 740, fit_size(ctx, p.get("next_title", ""), 72, 1400), P['white'], 'c')
        if p.get("question"): text(ctx, "Comment: " + p["question"], W / 2, 860, fit_size(ctx, "Comment: " + p["question"], 44, 1400), hexc('#E1E1E1'), 'c')
    pop_draw(ctx, t, 1.4, W / 2, 750, nxt)


def draw_frame(ctx, t, S):
    ctx.set_source_rgb(1, 1, 1); ctx.paint()
    TEMPLATES[S.tpl](ctx, t, S)
