"""Shared 2D motion-graphics kit (cairo, 1920x1080, 30 fps). Ported from the hand-built Off-Grid Basics
pipeline (S1/S2E1 anim_lib.py) with the per-episode timeline coupling removed."""
import math
import os

import cairocffi as cairo
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from ..config import font_path

W, H, FPS = 1920, 1080, 30
BOLD = font_path(True)
REG = font_path(False)


def hexc(h): return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


P = {k: hexc(v) for k, v in dict(
    sky1='#BFE0F2', sky2='#EEF7FB', grass='#7DBB5E', grass_d='#5E9B45', ink='#24323D', white='#FFFFFF', amber='#F4B942',
    amber_d='#C98F1C', water='#4FB3E8', water_d='#2E8FCC', water_l='#A8DDF6', blue='#2F6FB5', blue_d='#1F4F86', blue_l='#5B93D1',
    brown='#6E4B35', brown_l='#8C6449', metal='#C3CAD0', metal_d='#7C8790', brass='#D9A93A', red='#E0583F', red_l='#F7C6BC',
    green='#43A447', green_l='#CDEBC6', wood='#C89B62', wood_d='#9C7341', paper='#FBF6EC', paper2='#F1E8D6', slate='#2E3B45',
    slate2='#1D262D', heat='#F07B3F', air='#9FC9E0', money='#3E9A5B', soil='#A27D58', yellow='#FAD233', orange='#F39C34').items()}
FLOW_COL = dict(power=P['amber'], water=P['water'], heat=P['heat'], air=P['air'], money=P['money'], generic=P['blue_l'])

# ---------- easing / timing ----------
def clamp(x, a=0.0, b=1.0): return a if x < a else b if x > b else x
def seg(t, a, b): return clamp((t - a) / (b - a)) if b > a else float(t >= a)
def ease(x): x = clamp(x); return x * x * (3 - 2 * x)
def eio(t, a, b): return ease(seg(t, a, b))
def back(x):
    x = clamp(x); c = 1.70158; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def lerp(a, b, x): return a + (b - a) * x


# ---------- primitives ----------
def col(ctx, c, a=1.0):
    if len(c) == 4: ctx.set_source_rgba(*c)
    else: ctx.set_source_rgba(c[0], c[1], c[2], a)
def rrect(ctx, x, y, w, h, r):
    r = max(0, min(r, w / 2, h / 2)); ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0); ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi); ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); ctx.close_path()
def fs(ctx, fill=None, stroke=P['ink'], lw=4, a=1.0):
    if fill is not None:
        col(ctx, fill, a)
        if stroke is not None: ctx.fill_preserve()
        else: ctx.fill(); return
    if stroke is not None:
        col(ctx, stroke, a); ctx.set_line_width(lw); ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.stroke()
    else: ctx.new_path()
def box(ctx, x, y, w, h, fill, r=0, stroke=P['ink'], lw=4, a=1.0):
    if r: rrect(ctx, x, y, w, h, r)
    else: ctx.rectangle(x, y, w, h)
    fs(ctx, fill, stroke, lw, a)
def circle(ctx, x, y, r, fill, stroke=P['ink'], lw=4, a=1.0):
    ctx.new_sub_path(); ctx.arc(x, y, max(r, 0.01), 0, 2 * math.pi); fs(ctx, fill, stroke, lw, a)
def ellipse(ctx, x, y, rx, ry, fill, stroke=P['ink'], lw=4, a=1.0):
    ctx.save(); ctx.translate(x, y); ctx.scale(max(rx, 0.01), max(ry, 0.01)); ctx.new_sub_path(); ctx.arc(0, 0, 1, 0, 2 * math.pi); ctx.restore()
    fs(ctx, fill, stroke, lw, a)
def line(ctx, pts, c=P['ink'], lw=4, a=1.0, dash=None, off=0):
    ctx.move_to(*pts[0])
    for p in pts[1:]: ctx.line_to(*p)
    if dash: ctx.set_dash(dash, off)
    fs(ctx, None, c, lw, a); ctx.set_dash([])
def poly(ctx, pts, fill, stroke=P['ink'], lw=4, a=1.0):
    ctx.move_to(*pts[0])
    for p in pts[1:]: ctx.line_to(*p)
    ctx.close_path(); fs(ctx, fill, stroke, lw, a)

def font(ctx, size, bold=True):
    ctx.select_font_face('DejaVu Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
def text(ctx, s, x, y, size, c=P['ink'], align='l', a=1.0, bold=True):
    """y is the baseline"""
    if a <= 0 or not s: return 0
    font(ctx, size, bold); e = ctx.text_extents(s)
    dx = {'l': 0, 'c': -e[4] / 2, 'r': -e[4]}[align]
    ctx.move_to(x + dx, y); col(ctx, c, a); ctx.show_text(s); return e[4]
def twidth(ctx, s, size, bold=True): font(ctx, size, bold); return ctx.text_extents(s)[4]
def fit_size(ctx, s, size, maxw, minsize=16, bold=True):
    while size > minsize and twidth(ctx, s, size, bold) > maxw: size -= 1
    return size
def wrap(ctx, s, size, maxw, bold=True):
    words, lines, cur = s.split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if cur and twidth(ctx, t, size, bold) > maxw: lines.append(cur); cur = w
        else: cur = t
    if cur: lines.append(cur)
    return lines
def text_box(ctx, s, x, y, maxw, size, c=P['ink'], align='l', a=1.0, max_lines=2, lh=1.22, bold=True, minsize=18):
    """wrap into <= max_lines lines (shrinking if needed); y = first baseline. Returns block height."""
    while True:
        lines = wrap(ctx, s, size, maxw, bold)
        if (len(lines) <= max_lines and all(twidth(ctx, l, size, bold) <= maxw for l in lines)) or size <= minsize: break
        size -= 2
    for i, l in enumerate(lines[:max_lines]): text(ctx, l, x, y + i * size * lh, size, c, align, a, bold)
    return len(lines[:max_lines]) * size * lh

def arrow(ctx, x0, y0, x1, y1, c=P['ink'], lw=8, head=26, a=1.0):
    ang = math.atan2(y1 - y0, x1 - x0)
    bx, by = x1 - head * 0.8 * math.cos(ang), y1 - head * 0.8 * math.sin(ang)
    line(ctx, [(x0, y0), (bx, by)], c, lw, a)
    poly(ctx, [(x1, y1), (x1 - head * math.cos(ang - 0.45), y1 - head * math.sin(ang - 0.45)),
               (x1 - head * math.cos(ang + 0.45), y1 - head * math.sin(ang + 0.45))], c, None, a=a)

def chip(ctx, s, x, y, size=40, fill=P['white'], c=P['ink'], a=1.0, align='c', border=P['ink'], pad=22):
    if a <= 0 or not s: return 0
    w = twidth(ctx, s, size) + 2 * pad; h = size * 1.55
    x0 = x - w / 2 if align == 'c' else (x if align == 'l' else x - w)
    ctx.push_group()
    box(ctx, x0, y - h / 2, w, h, fill, r=h / 2, stroke=border, lw=4)
    text(ctx, s, x0 + pad, y + size * 0.36, size, c)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a)
    return w

def check(ctx, x, y, s, a=1.0, c=P['green'], prog=1.0):
    if a <= 0: return
    ctx.push_group(); circle(ctx, x, y, s, c, P['ink'], 5)
    pts = [(x - s * 0.45, y + s * 0.02), (x - s * 0.1, y + s * 0.38), (x + s * 0.5, y - s * 0.35)]
    if prog < 1:
        L1 = math.dist(pts[0], pts[1]); L2 = math.dist(pts[1], pts[2]); d = (L1 + L2) * clamp(prog)
        if d <= L1: pts = [pts[0], (lerp(pts[0][0], pts[1][0], d / L1), lerp(pts[0][1], pts[1][1], d / L1))]
        else: f = (d - L1) / L2; pts = [pts[0], pts[1], (lerp(pts[1][0], pts[2][0], f), lerp(pts[1][1], pts[2][1], f))]
    if prog > 0.02: line(ctx, pts, P['white'], s * 0.2)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a)
def xmark(ctx, x, y, s, a=1.0):
    if a <= 0: return
    ctx.push_group(); circle(ctx, x, y, s, P['red'], P['ink'], 5)
    line(ctx, [(x - s * .4, y - s * .4), (x + s * .4, y + s * .4)], P['white'], s * .2)
    line(ctx, [(x + s * .4, y - s * .4), (x - s * .4, y + s * .4)], P['white'], s * .2)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a)
def warnmark(ctx, x, y, s, a=1.0):
    if a <= 0: return
    ctx.push_group()
    poly(ctx, [(x, y - s), (x + s * 1.05, y + s * 0.8), (x - s * 1.05, y + s * 0.8)], P['amber'], P['ink'], 5)
    line(ctx, [(x, y - s * 0.4), (x, y + s * 0.25)], P['ink'], s * 0.18); circle(ctx, x, y + s * 0.52, s * 0.1, P['ink'], None)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a)

def dim_h(ctx, x0, x1, y, label, a=1.0, size=34, c=None):
    if a <= 0: return
    c = c or P['red']
    ctx.push_group()
    line(ctx, [(x0, y), (x1, y)], c, 4)
    for xx, d in ((x0, 1), (x1, -1)):
        poly(ctx, [(xx, y), (xx + d * 18, y - 10), (xx + d * 18, y + 10)], c, None)
        line(ctx, [(xx, y - 18), (xx, y + 18)], c, 3)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a)
    chip(ctx, label, (x0 + x1) / 2, y - 40, size, P['white'], c, a, 'c', c, 16)
def dim_v(ctx, x, y0, y1, label, a=1.0, size=34, side='r', c=None):
    if a <= 0: return
    c = c or P['red']
    ctx.push_group()
    line(ctx, [(x, y0), (x, y1)], c, 4)
    for yy, d in ((y0, 1), (y1, -1)):
        poly(ctx, [(x, yy), (x - 10, yy + d * 18), (x + 10, yy + d * 18)], c, None)
        line(ctx, [(x - 18, yy), (x + 18, yy)], c, 3)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(a)
    chip(ctx, label, x + (24 if side == 'r' else -24), (y0 + y1) / 2, size, P['white'], c, a, 'l' if side == 'r' else 'r', c, 16)

def partial_poly(pts, prog):
    """polyline truncated at fraction prog of its length"""
    L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:])); d = L * clamp(prog); out = [pts[0]]
    for p0, p1 in zip(pts, pts[1:]):
        sl = math.dist(p0, p1)
        if d >= sl: out.append(p1); d -= sl
        else:
            f = d / sl if sl else 0; out.append((p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f)); break
    return out
def bez(p0, p1, p2, p3, prog=1.0, n=60):
    out = []
    for i in range(n + 1):
        u = prog * i / n; m = 1 - u
        out.append((m ** 3 * p0[0] + 3 * m * m * u * p1[0] + 3 * m * u * u * p2[0] + u ** 3 * p3[0],
                    m ** 3 * p0[1] + 3 * m * m * u * p1[1] + 3 * m * u * u * p2[1] + u ** 3 * p3[1]))
    return out
def point_at(pts, f):
    """point at fraction f along polyline"""
    return partial_poly(pts, f)[-1]

def pop_draw(ctx, t, ta, cx, cy, fn, dur=0.45):
    u = seg(t, ta, ta + dur)
    if u <= 0: return 0.0
    s = 0.6 + 0.4 * back(u)
    ctx.save(); ctx.translate(cx, cy); ctx.scale(s, s); ctx.translate(-cx, -cy)
    ctx.push_group(); fn(); ctx.pop_group_to_source(); ctx.paint_with_alpha(ease(min(u * 1.6, 1))); ctx.restore()
    return u

# ---------- backgrounds ----------
def bg_paper(ctx, grid=True):
    g = cairo.RadialGradient(W * 0.45, H * 0.4, 100, W * 0.45, H * 0.4, 1300)
    g.add_color_stop_rgb(0, *P['paper']); g.add_color_stop_rgb(1, *P['paper2'])
    ctx.rectangle(0, 0, W, H); ctx.set_source(g); ctx.fill()
    if grid:
        for x in range(0, W, 60): line(ctx, [(x, 0), (x, H)], P['wood'], 1, 0.12)
        for y in range(0, H, 60): line(ctx, [(0, y), (W, y)], P['wood'], 1, 0.12)
def bg_outdoor(ctx, gy=900):
    g = cairo.LinearGradient(0, 0, 0, gy); g.add_color_stop_rgb(0, *P['sky1']); g.add_color_stop_rgb(1, *P['sky2'])
    ctx.rectangle(0, 0, W, gy); ctx.set_source(g); ctx.fill()
    for (amp, base, c, ph) in ((40, gy - 120, hexc('#B5D9A0'), 0.3), (28, gy - 60, hexc('#A3CE8C'), 1.7)):
        ctx.move_to(0, gy)
        for x in range(0, W + 41, 40): ctx.line_to(x, base - amp * math.sin(x / 260 + ph) - 0.5 * amp * math.sin(x / 97 + ph * 2))
        ctx.line_to(W, gy); ctx.close_path(); col(ctx, c); ctx.fill()
    box(ctx, 0, gy, W, H - gy, P['grass'], stroke=None); box(ctx, 0, gy, W, 12, P['grass_d'], stroke=None)
def bg_dark(ctx):
    g = cairo.LinearGradient(0, 0, W, H); g.add_color_stop_rgb(0, *P['slate']); g.add_color_stop_rgb(1, *P['slate2'])
    ctx.rectangle(0, 0, W, H); ctx.set_source(g); ctx.fill()

def brand(ctx, dark=False):
    s = 'OFF-GRID BASICS'; w = twidth(ctx, s, 28)
    box(ctx, 50, H - 86, w + 44, 52, P['ink'], r=26, stroke=None, a=0.85)
    text(ctx, s, 72, H - 50, 28, P['amber'])

def title_bar(ctx, title, t=10.0, y=44, sub=None):
    """white pill title at the top-left with an amber tab"""
    if not title: return
    size = fit_size(ctx, title, 52, W - 260)
    w = twidth(ctx, title, size) + 90; u = eio(t, 0, 0.5)
    ctx.push_group()
    box(ctx, 50, y, w, 96, P['white'], r=26, lw=4)
    box(ctx, 50, y, 26, 96, P['amber'], r=0, stroke=None)
    rrect(ctx, 50, y, w, 96, 26); fs(ctx, None, P['ink'], 4)
    text(ctx, title, 100, y + 66, size)
    ctx.pop_group_to_source(); ctx.paint_with_alpha(u)
    if sub: text(ctx, sub, 100, y + 140, 30, P['metal_d'], a=u)

def kicker(ctx, s, y=40, a=1.0):
    size = fit_size(ctx, s, 46, W - 200); w = twidth(ctx, s, size) + 60
    ctx.push_group(); box(ctx, (W - w) / 2, y, w, size + 34, P['amber'], r=14, stroke=None)
    text(ctx, s, W / 2, y + size + 6, size, P['ink'], 'c'); ctx.pop_group_to_source(); ctx.paint_with_alpha(a)

# ---------- PIL / photo helpers ----------
def pil_to_surface(im):
    im = im.convert('RGBA'); arr = np.array(im, dtype=np.uint8)
    a = arr[:, :, 3:4].astype(np.uint16)
    pre = (arr[:, :, :3].astype(np.uint16) * a // 255).astype(np.uint8)
    bgra = np.dstack([pre[:, :, 2], pre[:, :, 1], pre[:, :, 0], arr[:, :, 3]]).copy()
    h, w = bgra.shape[:2]; stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, w)
    buf = bytearray(stride * h); mv = np.frombuffer(buf, np.uint8).reshape(h, stride)
    mv[:, :w * 4] = bgra.reshape(h, w * 4)
    s = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, w, h, stride); s._keep = buf
    return s

def paint_surface(ctx, surf, x, y, scale=1.0, a=1.0):
    if a <= 0 or scale <= 0 or surf is None: return
    w, h = surf.get_width(), surf.get_height()
    ctx.save(); ctx.translate(x + w / 2, y + h / 2); ctx.scale(scale, scale); ctx.translate(-w / 2, -h / 2)
    ctx.set_source_surface(surf, 0, 0); ctx.paint_with_alpha(a); ctx.restore()

def cover(im, w, h):
    sw, sh = im.size; r = max(w / sw, h / sh); im = im.resize((max(w, round(sw * r)), max(h, round(sh * r))), Image.LANCZOS)
    l = (im.width - w) // 2; t = (im.height - h) // 2
    return im.crop((l, t, l + w, t + h))

_cache = {}
def photo_bg(path, dark=0.38, blur=16, w=W, h=H):
    """blurred, darkened full-frame photo surface; None path -> None"""
    k = ('bg', path, dark, blur, w, h)
    if k in _cache: return _cache[k]
    if not path or not os.path.exists(path): return None
    im = cover(Image.open(path).convert('RGB'), w, h)
    if blur: im = im.filter(ImageFilter.GaussianBlur(blur))
    im = ImageEnhance.Brightness(im).enhance(dark)
    _cache[k] = pil_to_surface(im); return _cache[k]

def photo_full(path, w=int(W * 1.12), h=int(H * 1.12)):
    """sharp oversize photo for Ken Burns moves"""
    k = ('full', path, w, h)
    if k in _cache: return _cache[k]
    if not path or not os.path.exists(path): return None
    im = cover(Image.open(path).convert('RGB'), w, h)
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.08)).enhance(1.04)
    _cache[k] = pil_to_surface(im); return _cache[k]

def photo_card(path, label, w, h, icon_fn=None):
    """white card: photo (or drawn icon if no photo) + label underneath"""
    k = ('card', path, label, w, h)
    if k in _cache: return _cache[k]
    c = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(c)
    d.rounded_rectangle((0, 0, w - 1, h - 1), 18, fill=(255, 255, 255, 255), outline=(36, 50, 61, 255), width=4)
    ih, iw = h - 64, w - 16
    if path and os.path.exists(path):
        im = cover(Image.open(path).convert('RGB'), iw, ih)
        mask = Image.new('L', (iw, ih), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, iw - 1, ih - 1), 12, fill=255)
        c.paste(im, (8, 8), mask)
    else:
        d.rounded_rectangle((8, 8, 8 + iw, 8 + ih), 12, fill=(241, 232, 214, 255))
    fsz = 30; f = ImageFont.truetype(BOLD, fsz)
    while d.textlength(label, font=f) > w - 24 and fsz > 17: fsz -= 1; f = ImageFont.truetype(BOLD, fsz)
    tw = d.textlength(label, font=f); d.text(((w - tw) / 2, h - 50), label, font=f, fill=(36, 50, 61, 255))
    surf = pil_to_surface(c)
    if not (path and os.path.exists(path)) and icon_fn:  # draw an icon into the empty photo area
        ctx = cairo.Context(surf); icon_fn(ctx, w / 2, 8 + ih / 2, min(iw, ih) * 0.36)
    _cache[k] = surf; return surf
