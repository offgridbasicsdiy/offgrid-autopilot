"""Code-drawn, animated icons. Each draws in a 200x200 unit box centred on (x, y), scaled so the box
radius is s pixels. When active, each icon plays its own small motion (drill spins, saw cuts, sun turns...)."""
import math

from .lib import P, box, circle, ellipse, line, poly, fs, text, hexc

INK = P['ink']


def _sun(c, t, a):
    rot = t * 0.8 if a else 0
    for k in range(10):
        ang = rot + k * math.pi / 5
        line(c, [(math.cos(ang) * 58, math.sin(ang) * 58), (math.cos(ang) * (84 + 6 * math.sin(t * 6 + k) * a), math.sin(ang) * (84 + 6 * math.sin(t * 6 + k) * a))], P['orange'], 10)
    circle(c, 0, 0, 44, P['yellow'], INK, 6)

def _panel(c, t, a):
    poly(c, [(-80, 50), (80, 50), (60, -55), (-60, -55)], P['blue'], INK, 6)
    for k in range(1, 4):
        x0 = -80 + k * 40; x1 = -60 + k * 30; line(c, [(x0, 50), (x1, -55)], P['blue_l'], 4)
    line(c, [(-70, 0), (70, 0)], P['blue_l'], 4)
    line(c, [(0, 50), (0, 85)], INK, 8); line(c, [(-30, 85), (30, 85)], INK, 8)
    if a:
        g = (math.sin(t * 4) + 1) / 2
        poly(c, [(-50, -45), (-20, -45), (-40, 40), (-70, 40)], (1, 1, 1), None, a=0.25 + 0.25 * g)

def _battery(c, t, a):
    box(c, -60, -70, 120, 150, P['slate'], r=14, lw=6)
    box(c, -36, -86, 22, 18, P['red'], lw=4); box(c, 14, -86, 22, 18, P['metal_d'], lw=4)
    lvl = (0.35 + 0.6 * ((t * 0.4) % 1)) if a else 0.75
    box(c, -42, 62 - 112 * lvl, 84, 112 * lvl, P['green'], r=6, stroke=None)
    text(c, '+', -25, -94, 30, P['red'], 'c'); text(c, '−', 25, -94, 30, INK, 'c')

def _plug(c, t, a):
    dx = -20 * abs(math.sin(t * 2)) if a else 0
    box(c, 20, -60, 60, 120, P['white'], r=12, lw=6)
    circle(c, 50, -20, 7, INK, None); circle(c, 50, 20, 7, INK, None)
    c.save(); c.translate(dx, 0)
    box(c, -70, -36, 60, 72, P['slate'], r=10, lw=6)
    line(c, [(-10, -16), (14, -16)], P['metal'], 9); line(c, [(-10, 16), (14, 16)], P['metal'], 9)
    line(c, [(-70, 0), (-100, 0)], INK, 10)
    c.restore()

def _bolt(c, t, a):
    al = 0.6 + 0.4 * abs(math.sin(t * 7)) if a else 1
    poly(c, [(15, -90), (-45, 10), (-5, 10), (-20, 90), (45, -15), (5, -15)], P['yellow'], INK, 6, a=al)

def _fuse(c, t, a):
    box(c, -80, -26, 160, 52, P['white'], r=24, lw=6)
    box(c, -90, -20, 24, 40, P['metal'], r=5, lw=4); box(c, 66, -20, 24, 40, P['metal'], r=5, lw=4)
    pts = [(-62 + k * 12, (8 if k % 2 else -8)) for k in range(11)]
    line(c, pts, P['red'] if a and (t % 1.2) > 0.9 else P['metal_d'], 4)
    text(c, '150A', 0, 52, 26, INK, 'c')

def _wire(c, t, a):
    pts = [(-90, 40), (-40, -40), (20, 40), (90, -30)]
    line(c, pts, INK, 22); line(c, pts, P['red'], 14)
    if a:
        line(c, pts, (1, 1, 1), 5, 0.8, dash=[10, 22], off=-t * 120)
    box(c, -100, 30, 22, 22, P['metal'], r=4, lw=3); box(c, 80, -40, 22, 22, P['metal'], r=4, lw=3)

def _inverter(c, t, a):
    box(c, -80, -50, 160, 100, P['metal'], r=12, lw=6)
    for k in range(5): line(c, [(-60 + k * 20, -40), (-60 + k * 20, 40)], P['metal_d'], 5)
    box(c, 28, -30, 40, 26, P['white'], r=4, lw=3); circle(c, 48, 22, 8, P['green'] if a and int(t * 2) % 2 else P['metal_d'], INK, 3)
    pts = [(-90 + k * 6, -70 + 12 * math.sin(k * 0.6 + (t * 6 if a else 0))) for k in range(31)]
    line(c, pts, P['amber_d'], 5)

def _controller(c, t, a):
    box(c, -70, -80, 140, 160, P['blue_d'], r=14, lw=6)
    box(c, -46, -56, 92, 50, P['water_l'], r=6, lw=4)
    text(c, f'{(13.2 + (0.4 * math.sin(t * 3) if a else 0)):.1f}V', 0, -20, 28, INK, 'c')
    for k in range(3): circle(c, -36 + k * 36, 40, 10, [P['green'], P['amber'], P['red']][k], INK, 3)

def _meter(c, t, a):
    box(c, -60, -85, 120, 170, P['amber'], r=16, lw=6)
    box(c, -42, -66, 84, 56, P['water_l'], r=6, lw=4)
    ang = (-0.6 + 1.2 * (math.sin(t * 2) + 1) / 2) if a else 0.1
    line(c, [(0, -14), (math.sin(ang) * 40, -14 - math.cos(ang) * 40)], INK, 4)
    circle(c, 0, 34, 26, P['slate'], INK, 5); line(c, [(0, 34), (16, 20)], P['white'], 5)

def _bulb(c, t, a):
    g = 0.5 + 0.5 * abs(math.sin(t * 2.5)) if a else 1
    circle(c, 0, -20, 70, P['yellow'], None, a=0.25 * g)
    circle(c, 0, -20, 50, P['yellow'], INK, 6)
    box(c, -22, 28, 44, 40, P['metal'], r=6, lw=5)
    line(c, [(-12, -10), (0, 10), (12, -10)], P['orange'], 5)

def _fridge(c, t, a):
    box(c, -55, -90, 110, 180, P['white'], r=14, lw=6)
    line(c, [(-55, -25), (55, -25)], INK, 5)
    line(c, [(-38, -70), (-38, -42)], INK, 7); line(c, [(-38, -5), (-38, 40)], INK, 7)
    if a:
        for k in range(3):
            y = 70 - ((t * 30 + k * 25) % 70)
            text(c, '*', 30 + 8 * math.sin(t + k), y, 24, P['water_d'], 'c')

def _house(c, t, a):
    poly(c, [(-90, -5), (0, -85), (90, -5)], P['red'], INK, 6)
    box(c, -70, -5, 140, 90, hexc('#EADFC8'), lw=6)
    box(c, -18, 30, 36, 55, P['brown'], lw=5)
    lit = a and int(t * 1.5) % 2 == 0
    box(c, -58, 12, 30, 28, P['yellow'] if lit else P['water_l'], lw=4); box(c, 28, 12, 30, 28, P['yellow'] if lit else P['water_l'], lw=4)

def _drop(c, t, a):
    dy = 10 * math.sin(t * 3) if a else 0
    c.save(); c.translate(0, dy)
    c.move_to(0, -85); c.curve_to(30, -40, 60, -5, 60, 25); c.curve_to(60, 60, 30, 85, 0, 85); c.curve_to(-30, 85, -60, 60, -60, 25)
    c.curve_to(-60, -5, -30, -40, 0, -85); fs(c, P['water'], INK, 6)
    ellipse(c, -22, 30, 10, 20, (1, 1, 1), None, a=0.6)
    c.restore()

def _barrel(c, t, a):
    box(c, -60, -85, 120, 170, P['blue'], r=20, lw=6)
    for y in (-30, 30): box(c, -66, y - 8, 132, 16, P['blue_d'], r=8, lw=4)
    if a: ellipse(c, 0, -85, 40, 8, P['water'], None)

def _filter(c, t, a):
    poly(c, [(-70, -80), (70, -80), (25, 20), (25, 80), (-25, 80), (-25, 20)], P['white'], INK, 6)
    for k, colr in enumerate((P['soil'], P['slate'], hexc('#E5D3A1'))):
        y = -60 + k * 25; w = 60 - k * 15; box(c, -w, y, 2 * w, 22, colr, stroke=None)
    if a:
        y = 85 + ((t * 60) % 30); circle(c, 0, y, 7, P['water'], None)

def _pipe(c, t, a):
    box(c, -90, -22, 120, 44, P['white'], lw=6); box(c, 30, -22, 44, 110, P['white'], lw=6)
    box(c, 22, -30, 60, 60, P['metal'], r=6, lw=5)
    if a: line(c, [(-80, 0), (52, 0), (52, 80)], P['water'], 10, dash=[14, 16], off=-t * 80)

def _faucet(c, t, a):
    box(c, -80, -50, 100, 34, P['metal'], r=10, lw=6); box(c, 10, -50, 34, 70, P['metal'], r=10, lw=6)
    box(c, -60, -80, 50, 22, P['red'], r=8, lw=5)
    if a:
        for k in range(3):
            y = 30 + ((t * 120 + k * 25) % 70); circle(c, 27, y, 7, P['water'], None)

def _snow(c, t, a):
    rot = t * 0.5 if a else 0
    c.save(); c.rotate(rot)
    for k in range(6):
        ang = k * math.pi / 3; ex, ey = math.cos(ang) * 80, math.sin(ang) * 80
        line(c, [(0, 0), (ex, ey)], P['water_d'], 9)
        for f in (0.55,):
            bx, by = math.cos(ang) * 80 * f, math.sin(ang) * 80 * f
            for s in (-1, 1):
                line(c, [(bx, by), (bx + math.cos(ang + s * 0.8) * 22, by + math.sin(ang + s * 0.8) * 22)], P['water_d'], 7)
    c.restore()

def _thermo(c, t, a):
    box(c, -18, -85, 36, 130, P['white'], r=18, lw=6); circle(c, 0, 60, 30, P['red'], INK, 6)
    lv = (0.3 + 0.6 * ((math.sin(t * 1.5) + 1) / 2)) if a else 0.5
    box(c, -8, 40 - 110 * lv, 16, 110 * lv + 10, P['red'], stroke=None)
    for k in range(5): line(c, [(18, -70 + k * 25), (32, -70 + k * 25)], INK, 4)

def _flame(c, t, a):
    f = 1 + 0.08 * math.sin(t * 12) if a else 1
    c.save(); c.scale(1, f)
    c.move_to(0, -90); c.curve_to(50, -30, 70, 20, 50, 55); c.curve_to(30, 90, -30, 90, -50, 55); c.curve_to(-70, 20, -30, -20, 0, -90)
    fs(c, P['heat'], INK, 6)
    c.move_to(0, -20); c.curve_to(25, 10, 35, 40, 20, 60); c.curve_to(10, 75, -10, 75, -20, 60); c.curve_to(-35, 40, -10, 10, 0, -20)
    fs(c, P['yellow'], None)
    c.restore()

def _wrench(c, t, a):
    c.save(); c.rotate(-0.7 + (0.5 * math.sin(t * 4) if a else 0))
    box(c, -14, -20, 28, 110, P['metal'], r=12, lw=6)
    circle(c, 0, -50, 38, P['metal'], INK, 6); box(c, -14, -95, 28, 40, P['paper'], stroke=None)
    line(c, [(-14, -88), (-14, -60)], INK, 6); line(c, [(14, -88), (14, -60)], INK, 6)
    c.restore()

def _drill(c, t, a):
    box(c, -60, -50, 110, 56, P['yellow'], r=20, lw=6); box(c, -10, 0, 40, 80, P['slate'], r=12, lw=6)
    box(c, -20, 70, 64, 28, P['yellow'], r=8, lw=5); box(c, -80, -36, 22, 28, INK, r=4, stroke=None)
    box(c, -118, -27, 40, 10, P['metal'], lw=3)
    if a:
        off = (t * 120) % 12
        for k in range(4): line(c, [(-118 + off + k * 10, -27), (-112 + off + k * 10, -17)], P['metal_d'], 3)

def _saw(c, t, a):
    dx = 30 * math.sin(t * 8) if a else 0
    box(c, -90, 50, 180, 30, P['wood'], lw=5)
    c.save(); c.translate(dx, 0)
    poly(c, [(-80, 40), (60, 40), (60, -10), (-60, 0)], P['metal'], INK, 5)
    for k in range(14): poly(c, [(-80 + k * 10, 40), (-75 + k * 10, 48), (-70 + k * 10, 40)], P['metal_d'], None)
    box(c, 55, -30, 45, 70, P['red'], r=14, lw=5)
    c.restore()
    if a: circle(c, 0, 82, 4 + 3 * abs(math.sin(t * 8)), P['wood_d'], None)

def _hammer(c, t, a):
    c.save(); c.rotate(-0.5 + (0.45 * abs(math.sin(t * 5)) if a else 0))
    box(c, -10, -30, 20, 120, P['wood'], r=8, lw=5); box(c, -50, -70, 100, 44, P['metal_d'], r=8, lw=6)
    c.restore()

def _tape(c, t, a):
    ext = (40 + 50 * (math.sin(t * 2) + 1) / 2) if a else 60
    box(c, -10, 30, ext + 10, 20, P['yellow'], lw=4)
    for k in range(int(ext / 10)): line(c, [(k * 10, 30), (k * 10, 38)], INK, 2)
    box(c, -80, -40, 90, 90, P['amber'], r=20, lw=6); circle(c, -35, 5, 16, P['slate'], INK, 4)

def _level(c, t, a):
    c.save(); c.rotate(0.06 * math.sin(t * 2) if a else 0)
    box(c, -95, -22, 190, 44, P['amber'], r=8, lw=6); box(c, -28, -14, 56, 28, hexc('#C0EE8C'), r=12, lw=4)
    circle(c, (14 * math.sin(t * 2)) if a else 0, 0, 8, P['white'], INK, 2)
    c.restore()

def _shovel(c, t, a):
    c.save(); c.rotate(0.3 + (0.3 * math.sin(t * 3) if a else 0))
    box(c, -8, -95, 16, 120, P['wood'], r=6, lw=5); box(c, -26, -100, 52, 16, P['slate'], r=6, lw=4)
    poly(c, [(-40, 20), (40, 20), (34, 70), (0, 95), (-34, 70)], P['metal'], INK, 6)
    c.restore()

def _pencil(c, t, a):
    dx = 30 * math.sin(t * 4) if a else 0
    line(c, [(-80, 80), (-80 + 60 + dx, 80)], P['blue'], 5)
    c.save(); c.translate(dx * 0.5, 0); c.rotate(0.8)
    box(c, -18, -90, 36, 140, P['yellow'], lw=6); poly(c, [(-18, 50), (18, 50), (0, 85)], P['wood'], INK, 5); box(c, -18, -100, 36, 16, P['red_l'], lw=4)
    c.restore()

def _calc(c, t, a):
    box(c, -60, -85, 120, 170, P['slate'], r=14, lw=6); box(c, -44, -68, 88, 40, P['water_l'], r=4, lw=3)
    hi = int(t * 4) % 9 if a else -1
    for k in range(9):
        x = -38 + (k % 3) * 38; y = -6 + (k // 3) * 34
        box(c, x - 13, y - 11, 26, 22, P['amber'] if k == hi else P['metal'], r=4, lw=2)

def _bill(c, t, a):
    box(c, -60, -85, 120, 170, P['white'], r=6, lw=6)
    for k in range(5): line(c, [(-40, -55 + k * 22), (40 - (k % 2) * 25, -55 + k * 22)], P['metal_d'], 5)
    box(c, -40, 50, 80, 22, P['amber'] if not a or int(t * 2) % 2 else P['yellow'], r=4, lw=3)
    text(c, 'kWh', 0, 68, 18, INK, 'c')

def _calendar(c, t, a):
    box(c, -75, -70, 150, 150, P['white'], r=12, lw=6); box(c, -75, -70, 150, 40, P['red'], r=12, lw=6)
    for k in range(3): line(c, [(-40 + k * 40, -84), (-40 + k * 40, -58)], INK, 7)
    day = (int(t * 1.5) % 30 + 1) if a else 3
    text(c, str(day), 0, 55, 62, INK, 'c')

def _clock(c, t, a):
    circle(c, 0, 0, 80, P['white'], INK, 7)
    for k in range(12): ang = k * math.pi / 6; line(c, [(math.cos(ang) * 64, math.sin(ang) * 64), (math.cos(ang) * 72, math.sin(ang) * 72)], INK, 4)
    m = t * 3 if a else 1.0; line(c, [(0, 0), (math.sin(m) * 58, -math.cos(m) * 58)], INK, 6)
    line(c, [(0, 0), (math.sin(m / 12 + 2) * 36, -math.cos(m / 12 + 2) * 36)], INK, 9)

def _dollar(c, t, a):
    dy = -12 * abs(math.sin(t * 3)) if a else 0
    circle(c, 0, dy, 75, P['money'], INK, 6); text(c, '$', 0, dy + 34, 100, P['white'], 'c')

def _check(c, t, a):
    from .lib import check
    check(c, 0, 0, 75, prog=(min(1, (t % 2) * 1.5) if a else 1))

def _warning(c, t, a):
    from .lib import warnmark
    s = 80 * (1 + (0.06 * math.sin(t * 6) if a else 0)); warnmark(c, 0, 5, s)

def _shield(c, t, a):
    c.move_to(0, -90); c.line_to(70, -60); c.curve_to(70, 20, 40, 65, 0, 90); c.curve_to(-40, 65, -70, 20, -70, -60); c.close_path()
    fs(c, P['green'], INK, 6)
    line(c, [(-28, 0), (-6, 24), (32, -22)], P['white'], 12)

def _seedling(c, t, a):
    g = (0.5 + 0.5 * ((t * 0.5) % 1)) if a else 1
    box(c, -60, 40, 120, 50, P['soil'], r=10, lw=5)
    line(c, [(0, 40), (0, 40 - 80 * g)], P['green'], 8)
    c.save(); c.translate(0, 40 - 70 * g); c.scale(g, g)
    c.move_to(0, 0); c.curve_to(-20, -40, -60, -30, -60, -10); c.curve_to(-40, 10, -15, 10, 0, 0); fs(c, P['grass'], INK, 4)
    c.move_to(0, 0); c.curve_to(20, -40, 60, -30, 60, -10); c.curve_to(40, 10, 15, 10, 0, 0); fs(c, P['grass'], INK, 4)
    c.restore()

def _egg(c, t, a):
    ang = 0.15 * math.sin(t * 5) if a else 0
    c.save(); c.rotate(ang); ellipse(c, 0, 5, 55, 75, hexc('#F3E3C3'), INK, 6); ellipse(c, -18, -20, 10, 18, (1, 1, 1), None, a=0.7); c.restore()

def _jar(c, t, a):
    box(c, -55, -60, 110, 150, P['water_l'], r=18, lw=6, a=0.9); box(c, -45, -85, 90, 30, P['amber'], r=6, lw=5)
    lv = 0.7
    box(c, -47, 82 - 120 * lv, 94, 120 * lv, P['red'], r=10, stroke=None, a=0.6)
    if a: circle(c, 10 * math.sin(t * 2), 40 - ((t * 30) % 60), 6, (1, 1, 1), None, a=0.8)

def _log(c, t, a):
    box(c, -85, -30, 150, 60, P['brown_l'], r=28, lw=6); ellipse(c, 65, 0, 22, 30, P['wood'], INK, 6)
    for r in (8, 16): circle(c, 65, 0, r, None, P['wood_d'], 3)
    if a: line(c, [(-60, -30), (-60 + 10 * math.sin(t * 6), -50)], P['heat'], 4)

def _bucket(c, t, a):
    poly(c, [(-65, -55), (65, -55), (50, 80), (-50, 80)], P['orange'], INK, 6)
    c.new_sub_path(); c.arc(0, -55, 65, math.pi, 2 * math.pi); fs(c, None, INK, 5)
    if a: ellipse(c, 0, -55, 55, 10, P['water'], None)

def _gear(c, t, a):
    rot = t * 1.2 if a else 0
    c.save(); c.rotate(rot)
    for k in range(8):
        c.save(); c.rotate(k * math.pi / 4); box(c, -14, -88, 28, 30, P['metal_d'], r=4, lw=5); c.restore()
    circle(c, 0, 0, 64, P['metal'], INK, 6); circle(c, 0, 0, 22, P['paper'], INK, 5)
    c.restore()

def _cloud(c, t, a):
    dx = 12 * math.sin(t * 1.5) if a else 0
    for ddx, dy, r in ((-40, 10, 40), (0, -15, 52), (45, 5, 42), (5, 25, 45)):
        circle(c, ddx + dx, dy, r, (0.93, 0.95, 0.97), None)
    c.move_to(-80 + dx, 40); c.line_to(85 + dx, 40); fs(c, None, INK, 0.1)

def _wind(c, t, a):
    for k, (y, L) in enumerate(((-40, 140), (0, 170), (40, 120))):
        off = ((t * 120 + k * 40) % 60) - 30 if a else 0
        line(c, [(-85 + off, y), (-85 + L + off, y)], P['air'], 12)
        c.new_sub_path(); c.arc(-85 + L + off, y - 16, 16, math.pi / 2, 2 * math.pi); fs(c, None, P['air'], 10)

def _phone(c, t, a):
    box(c, -45, -85, 90, 170, P['slate'], r=16, lw=6); box(c, -35, -68, 70, 120, P['water_l'], r=4, stroke=None)
    lv = ((t * 0.5) % 1) if a else 0.8
    box(c, -18, 10, 36, 22, None, r=3, stroke=INK, lw=3); box(c, -16, 12, 32 * lv, 18, P['green'], stroke=None)

def _box(c, t, a):
    poly(c, [(-70, -30), (0, -65), (70, -30), (0, 5)], hexc('#E3BF85'), INK, 5)
    poly(c, [(-70, -30), (0, 5), (0, 85), (-70, 50)], P['wood'], INK, 5); poly(c, [(70, -30), (0, 5), (0, 85), (70, 50)], P['wood_d'], INK, 5)
    if a: poly(c, [(-70, -30), (0, -65), (-15 + 10 * math.sin(t * 4), -95), (-85, -60)], hexc('#E3BF85'), INK, 4)

def _weld(c, t, a):
    box(c, -90, 30, 180, 26, P['metal_d'], lw=5); box(c, -10, -60, 20, 90, P['metal'], lw=5)
    if a:
        g = abs(math.sin(t * 20))
        circle(c, 0, 28, 18 + 10 * g, P['yellow'], None, a=0.8)
        for k in range(6):
            ang = -math.pi * (0.1 + 0.8 * k / 5); r = 30 + 40 * ((t * 3 + k * 0.2) % 1)
            circle(c, math.cos(ang) * r, 28 + math.sin(ang) * r, 4, P['orange'], None)

def _bolt_nut(c, t, a):
    ang = t * 2 if a else 0
    box(c, -14, -80, 28, 150, P['metal'], lw=5)
    for k in range(7): line(c, [(-14, -60 + k * 18), (14, -50 + k * 18)], P['metal_d'], 3)
    c.save(); c.translate(0, 10); c.rotate(ang)
    pts = [(math.cos(k * math.pi / 3) * 42, math.sin(k * math.pi / 3) * 42) for k in range(6)]
    poly(c, pts, P['metal_d'], INK, 6); circle(c, 0, 0, 16, P['paper'], INK, 4)
    c.restore()

def _leaf(c, t, a):
    ang = 0.2 * math.sin(t * 2) if a else 0
    c.save(); c.rotate(ang)
    c.move_to(-70, 60); c.curve_to(-70, -40, 20, -90, 80, -80); c.curve_to(80, -10, 30, 70, -70, 60); fs(c, P['grass'], INK, 6)
    line(c, [(-70, 60), (40, -45)], P['grass_d'], 5); c.restore()

ICON_FN = dict(sun=_sun, panel=_panel, battery=_battery, plug=_plug, bolt=_bolt, fuse=_fuse, wire=_wire, inverter=_inverter,
               controller=_controller, meter=_meter, bulb=_bulb, fridge=_fridge, house=_house, drop=_drop, barrel=_barrel,
               filter=_filter, pipe=_pipe, faucet=_faucet, snow=_snow, thermometer=_thermo, flame=_flame, wrench=_wrench,
               drill=_drill, saw=_saw, hammer=_hammer, tape=_tape, level=_level, shovel=_shovel, pencil=_pencil,
               calculator=_calc, bill=_bill, calendar=_calendar, clock=_clock, dollar=_dollar, check=_check,
               warning=_warning, shield=_shield, seedling=_seedling, egg=_egg, jar=_jar, log=_log, bucket=_bucket,
               gear=_gear, cloud=_cloud, wind=_wind, phone=_phone, box=_box, weld=_weld, bolt_nut=_bolt_nut, leaf=_leaf)


def icon(ctx, name, x, y, s, t=0.0, active=False, alpha=1.0):
    fn = ICON_FN.get(name, _gear)
    ctx.save(); ctx.translate(x, y); ctx.scale(s / 100, s / 100)
    if alpha < 1:
        ctx.push_group(); fn(ctx, t, active); ctx.pop_group_to_source(); ctx.paint_with_alpha(alpha)
    else:
        fn(ctx, t, active)
    ctx.restore()


def icon_fn(name):
    return lambda ctx, x, y, s: icon(ctx, name, x, y, s)
