"""Shorts renderer: 1080x1920 @ 30 fps. Each shot = one still animated with camera motion (push-in, pull-out, pans,
tilt), impact shake, a punch-in + flash on every cut, particle layers that drift at different speeds (fake parallax),
overlays (sparks, embers, aurora, snow, rain, ash, dust, stars, glitch, lightning, glow), colour grade, vignette and
big word-by-word captions. Shots render in parallel to separate segments (resumable), then join without re-encoding."""
import json
import math
import multiprocessing as mp
import os
import random
import shutil
import subprocess
import tempfile
import time

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from ..config import ROOT, ffprobe_duration, font_path, log, run

W, H, FPS = 1080, 1920, 30
BIG = (1320, 2346)
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-g", "30", "-r", str(FPS)]
FONT = os.path.join(ROOT, "assets", "fonts", "Montserrat-Variable.ttf")

GRADES = {  # (saturation, contrast, brightness, tint rgb, tint strength)
    "warm": (1.25, 1.10, 1.02, (255, 150, 60), 0.10), "cool": (1.15, 1.08, 1.0, (60, 140, 255), 0.10),
    "neon": (1.35, 1.12, 1.02, (200, 60, 255), 0.10), "fire": (1.30, 1.15, 1.0, (255, 90, 20), 0.14),
    "night": (1.05, 1.10, 0.82, (30, 40, 120), 0.16), "toxic": (1.25, 1.10, 1.0, (90, 255, 90), 0.10),
    "ice": (0.95, 1.05, 1.05, (150, 210, 255), 0.14), "none": (1.18, 1.06, 1.0, (255, 255, 255), 0.0)}


# ------------------------------------------------------------------ helpers
def ease(x):
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def caption_font(size):
    try:
        f = ImageFont.truetype(FONT, size)
        try:
            f.set_variation_by_name("Black")
        except Exception:  # noqa
            pass
        return f
    except Exception:  # noqa
        return ImageFont.truetype(font_path(True), size)


def prep_image(path, grade="none", palette="neon"):
    im = Image.open(path).convert("RGB")
    s = max(BIG[0] / im.width, BIG[1] / im.height)
    im = im.resize((max(BIG[0], round(im.width * s)), max(BIG[1], round(im.height * s))), Image.LANCZOS)
    if s > 1.6:  # upscaled model output: restore some crispness
        im = im.filter(ImageFilter.UnsharpMask(radius=2.2, percent=90, threshold=2))
    sat, con, bri, tint, k = GRADES.get(grade, GRADES["none"])
    im = ImageEnhance.Color(im).enhance(sat)
    im = ImageEnhance.Contrast(im).enhance(con)
    im = ImageEnhance.Brightness(im).enhance(bri)
    if k:
        im = Image.blend(im, ImageChops.multiply(im, Image.new("RGB", im.size, tint)).point(lambda v: min(255, int(v * 1.6))), k)
    return im


def vignette():
    y, x = np.ogrid[:H, :W]
    d = np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H * 0.47) / (H * 0.62)) ** 2)
    v = np.clip(1.0 - 0.55 * np.clip(d - 0.55, 0, 1) ** 1.4 * 1.8, 0.35, 1.0)
    return Image.fromarray((np.stack([v] * 3, -1) * 255).astype(np.uint8))


def motion(kind, u, alt=0):
    """-> zoom, ox, oy (fraction of the free margin, -1..1), rotation degrees."""
    z, ox, oy, rot = 1.0, 0.0, 0.0, 0.0
    if kind == "push_in": z, oy = 1.0 + 0.17 * u, -0.15 * u
    elif kind == "pull_out": z = 1.20 - 0.17 * u
    elif kind == "pan_left": z, ox = 1.12, 0.85 - 1.7 * u
    elif kind == "pan_right": z, ox = 1.12, -0.85 + 1.7 * u
    elif kind == "pan_up": z, oy = 1.12, 0.85 - 1.7 * u
    elif kind == "pan_down": z, oy = 1.12, -0.85 + 1.7 * u
    elif kind == "tilt": z, rot = 1.14 + 0.05 * u, -2.2 + 4.4 * u
    elif kind == "shake": z = 1.10 + 0.08 * u
    if alt:  # second framing of a long beat: clearly tighter and off-centre so it reads as a new shot
        z += 0.34; ox = ox * 0.4 + (0.6 if alt % 2 else -0.6); oy = oy * 0.5 - 0.25
    return z, ox, oy, rot


def shake_amp(shot, t):
    a = 0.0
    if shot.get("sfx") == "boom" or shot.get("motion") == "shake":
        a += 34 * math.exp(-t * 4.5)
    if shot.get("sfx") == "rumble":
        a += 9 + 10 * math.exp(-t * 2)
    if shot.get("motion") == "shake":
        a += 5
    return a


def _noise(t, seed, freqs=(11.0, 17.3, 23.1)):
    r = random.Random(seed)
    return sum(math.sin(2 * math.pi * f * t + r.uniform(0, 6.28)) for f in freqs) / len(freqs)


# ------------------------------------------------------------------ particles (stateless: position = f(time))
class Particles:
    KIND = {  # count, colour, size range, speed (px/s at full res), gravity, spread from bottom/top/everywhere, life
        "sparks": (70, (255, 210, 110), (3, 7), (300, 900), 900, "burst", (0.4, 1.2)),
        "embers": (90, (255, 140, 40), (3, 8), (60, 200), -60, "bottom", (2.0, 4.0)),
        "snow": (160, (235, 245, 255), (3, 8), (60, 160), 0, "top", (6, 10)),
        "ash": (150, (150, 140, 135), (3, 7), (40, 110), 0, "top", (6, 10)),
        "dust": (90, (150, 130, 105), (1.5, 3.5), (15, 50), 0, "any", (3, 6)),
        "rain": (220, (180, 210, 255), (2, 3), (1600, 2200), 0, "top", (0.8, 1.4)),
        "stars": (110, (255, 255, 255), (2, 5), (0, 4), 0, "any", (99, 99)),
    }

    def __init__(self, kind, seed, dur):
        self.kind = kind
        n, self.color, sz, sp, self.g, self.src, life = self.KIND[kind]
        r = random.Random(seed)
        self.p = []
        for i in range(n):
            depth = r.choice([0.6, 1.0, 1.6])  # far / mid / near layers move at different speeds (parallax)
            t0 = r.uniform(-life[1], dur)
            if self.src == "burst":
                t0 = r.uniform(-0.2, min(dur, 1.4)) + (r.random() < 0.3) * r.uniform(0, dur)
                x0, y0 = W * r.uniform(0.25, 0.75), H * r.uniform(0.25, 0.55)
                a = r.uniform(0, 2 * math.pi); v = r.uniform(*sp)
                vx, vy = math.cos(a) * v, math.sin(a) * v - 300
            elif self.src == "bottom":
                x0, y0, vx, vy = r.uniform(0, W), H + 20, r.uniform(-40, 40), -r.uniform(*sp)
            elif self.src == "top":
                x0, y0 = r.uniform(-200, W + 200), -20
                vx, vy = (r.uniform(-120, -60) if kind == "rain" else r.uniform(-40, 40)), r.uniform(*sp)
                t0 = r.uniform(-life[1], dur); x0 += 0
            else:
                x0, y0, vx, vy = r.uniform(0, W), r.uniform(0, H), r.uniform(-sp[1], sp[1]), r.uniform(-sp[1], sp[1])
                t0 = -1
            self.p.append((t0, x0, y0, vx * depth, vy * depth, r.uniform(*sz) * depth, r.uniform(*life), depth, r.uniform(0, 6.28)))

    def draw(self, d, t, cam_dx, cam_dy, scale=0.5):
        for (t0, x0, y0, vx, vy, s, life, depth, ph) in self.p:
            age = t - t0
            if self.src in ("top", "bottom") and life < 50:
                age = age % life if age > 0 else age
            if age < 0 or (age > life and self.src != "any"):
                continue
            x = x0 + vx * age + cam_dx * depth
            y = y0 + vy * age + 0.5 * self.g * age * age + cam_dy * depth
            if self.src == "any":
                x, y = x % W, y % H
            if x < -20 or x > W + 20 or y < -60 or y > H + 60:
                continue
            fade = 1.0 if self.src == "any" else max(0.0, min(1.0, (life - age) / (0.35 * life), age / 0.15 + 0.2))
            if self.kind == "stars":
                fade = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * 3 + ph))
            c = tuple(int(v * fade) for v in self.color)
            X, Y, S = x * scale, y * scale, max(1.0, s * scale)
            if self.kind == "rain":
                d.line([(X, Y), (X + vx * 0.02 * scale, Y + vy * 0.025 * scale)], fill=c, width=max(1, int(S)))
            elif self.kind == "sparks":
                d.line([(X, Y), (X - vx * 0.03 * scale, Y - (vy + self.g * age) * 0.03 * scale)], fill=c, width=max(1, int(S)))
            else:
                d.ellipse([X - S, Y - S, X + S, Y + S], fill=c)


def aurora_layer(seed):
    """Soft animated aurora curtains (half resolution, additive)."""
    r = random.Random(seed)
    a = np.zeros((H // 2, W // 2, 3), np.float32)
    y = np.arange(H // 2)[:, None].astype(np.float32); x = np.arange(W // 2)[None, :].astype(np.float32)
    for col, off in (((60, 255, 150), 0.0), ((80, 200, 255), 1.3), ((190, 80, 255), 2.4)):
        c = H // 2 * (0.10 + 0.06 * off) + 45 * np.sin(x / 85 + off + r.uniform(0, 3)) + 20 * np.sin(x / 23 + off * 2)
        dy = y - c
        band = np.where(dy < 0, np.exp(-(dy / 28) ** 2), np.exp(-dy / 170))
        rays = 0.55 + 0.45 * np.sin(x / 7 + off + 0.6 * np.sin(x / 31)) ** 2
        a += (band * rays)[..., None] * np.array(col, np.float32)[None, None] * 0.38
    a *= np.clip(1.2 - y / (H // 2 * 0.75), 0, 1)[..., None]  # fade out towards the ground
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))


# ------------------------------------------------------------------ captions
def caption_groups(words, max_words=2, max_chars=14):
    """Group word timings into 1-2 word captions (break at punctuation)."""
    groups, cur = [], []
    for w in words:
        cur.append(w)
        txt = " ".join(x["w"] for x in cur)
        end_punct = w["w"][-1:] in ".,!?;:"
        if len(txt.split()) >= max_words or len(txt) >= max_chars or end_punct:
            groups.append(cur); cur = []
    if cur:
        groups.append(cur)
    out = []
    for i, g in enumerate(groups):
        t0 = g[0]["t"]; t1 = groups[i + 1][0]["t"] if i + 1 < len(groups) else g[-1]["t"] + g[-1]["d"] + 0.4
        out.append(dict(text=" ".join(x["w"] for x in g), t0=round(t0, 3), t1=round(min(t1, g[-1]["t"] + g[-1]["d"] + 0.6), 3)))
    return out


def attach_punct(words, beats):
    """edge-tts word boundaries drop punctuation; copy it back from the script text for nicer captions."""
    out = []
    for b_i, b in enumerate(beats):
        toks = b["text"].split()
        ws = [w for w in words if w["beat"] == b_i]
        j = 0
        for w in ws:
            core = "".join(ch for ch in w["w"].lower() if ch.isalnum())
            txt = w["w"]; n = max(1, len(w["w"].split()))  # edge-tts sometimes returns "In 1859" as one boundary
            for k in range(j, min(j + 3, len(toks))):
                joined = " ".join(toks[k:k + n])
                tc = "".join(ch for ch in joined.lower() if ch.isalnum())
                if core and (tc == core or tc.startswith(core) or core.startswith(tc)):
                    txt = joined.strip('"“”()'); j = k + n; break
            out.append(dict(w, w=txt))
    return out


class Captions:
    def __init__(self, groups, size=112, y=0.60):
        self.groups = groups; self.size = size; self.y = y; self.cache = {}

    def image(self, i):
        if i not in self.cache:
            txt = self.groups[i]["text"]
            size = self.size
            f = caption_font(size)
            d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
            while d0.textlength(txt, font=f) > W - 120 and size > 60:
                size -= 6; f = caption_font(size)
            tw = int(d0.textlength(txt, font=f)) + 60
            th = int(size * 1.6)
            im = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            sh = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
            ImageDraw.Draw(sh).text((30, 10 + size * 0.09), txt, font=f, fill=(0, 0, 0, 150), stroke_width=14, stroke_fill=(0, 0, 0, 150))
            im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(6)))
            d = ImageDraw.Draw(im)
            fill = (255, 226, 70, 255) if any(ch.isdigit() for ch in txt) else (255, 255, 255, 255)
            d.text((30, 10), txt, font=f, fill=fill, stroke_width=11, stroke_fill=(0, 0, 0, 255))
            self.cache[i] = im
        return self.cache[i]

    def draw(self, frame, t):
        for i, g in enumerate(self.groups):
            if g["t0"] <= t < g["t1"]:
                im = self.image(i)
                age = t - g["t0"]
                s = 1.0 + 0.22 * max(0.0, 1 - age / 0.11) ** 2
                if s > 1.001:
                    im = im.resize((int(im.width * s), int(im.height * s)), Image.BILINEAR)
                x = (W - im.width) // 2; y = int(H * self.y - im.height / 2)
                frame.paste(im, (x, y), im)
                return


# ------------------------------------------------------------------ shot rendering
_ST = {}


def _load(ep_dir):
    if _ST.get("dir") == ep_dir:
        return _ST
    plan = json.load(open(os.path.join(ep_dir, "shots.json")))
    _ST.clear()
    _ST.update(dir=ep_dir, plan=plan, vig=vignette(), caps=Captions(plan["captions"], plan.get("caption_size", 112), plan.get("caption_y", 0.60)))
    return _ST


def frame_at(st, shot, img, fxl, aur, f_local):
    t = f_local / FPS
    dur = shot["nframes"] / FPS
    u = t / max(dur, 0.01)
    z, ox, oy, rot = motion(shot["motion"], ease(0.15 + 0.7 * u) if shot["motion"].startswith("pan") else u, shot.get("sub", 0))
    if shot.get("cut", True) and t < 0.16:
        z *= 1 + 0.07 * (1 - t / 0.16) ** 2
    BW, BH = img.size
    m0 = max(W / BW, H / BH)
    rr = math.radians(rot)
    z *= 1 + abs(rr) * 0.7
    m = m0 * z
    halfw, halfh = W / 2 / m, H / 2 / m
    cx = BW / 2 + ox * max(0, BW / 2 - halfw)
    cy = BH / 2 + oy * max(0, BH / 2 - halfh)
    a = shake_amp(shot, t)
    sx = a * _noise(t, shot["idx"] * 3 + 1); sy = a * _noise(t, shot["idx"] * 3 + 2)
    cx -= sx / m; cy -= sy / m
    ca, sa = math.cos(rr), math.sin(rr)
    # output (x, y) -> input: c_in + R(-rot) * ((x, y) - c_out) / m
    A, B = ca / m, sa / m
    D, E = -sa / m, ca / m
    C = cx - A * W / 2 - B * H / 2
    F = cy - D * W / 2 - E * H / 2
    fr = img.transform((W, H), Image.AFFINE, (A, B, C, D, E, F), resample=Image.BILINEAR)
    fx = shot.get("fx", "none")
    # overlays
    if aur is not None:
        lay = ImageChops.offset(aur, int(30 * math.sin(t * 0.8)), int(10 * math.sin(t * 0.5))).resize((W, H), Image.BILINEAR)
        k = 0.55 + 0.25 * math.sin(t * 1.7)
        fr = ImageChops.add(fr, Image.eval(lay, lambda v, k=k: int(v * k)))
    if fxl is not None:
        lay = Image.new("RGB", (W // 2, H // 2))
        fxl.draw(ImageDraw.Draw(lay), t, -sx * 0.6 - (ox * 40), -sy * 0.6 - (oy * 40), 0.5)
        if fxl.kind in ("sparks", "embers"):
            lay = ImageChops.add(lay, lay.filter(ImageFilter.GaussianBlur(4)))
        fr = ImageChops.add(fr, lay.resize((W, H), Image.BILINEAR))
    if fx == "glow" or fx == "aurora":
        small = fr.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BILINEAR)
        fr = Image.blend(fr, ImageChops.screen(fr, small), 0.45 + 0.15 * math.sin(t * 4))
    if fx == "lightning":
        for tl in (0.35, 1.3, 2.1):
            if tl <= t < tl + 0.1:
                fr = Image.blend(fr, Image.new("RGB", (W, H), (230, 240, 255)), 0.55)
    if fx == "glitch" and (int(t * FPS) % 17) < 3:
        arr = np.asarray(fr).copy(); r = random.Random(int(t * FPS) + shot["idx"])
        for _ in range(7):
            y0 = r.randint(0, H - 80); hh = r.randint(20, 120)
            arr[y0:y0 + hh] = np.roll(arr[y0:y0 + hh], r.randint(-60, 60), axis=1)
        arr[..., 0] = np.roll(arr[..., 0], 8, axis=1)
        fr = Image.fromarray(arr)
    fr = ImageChops.multiply(fr, st["vig"])
    # flash on cuts (bigger on impacts and "flash" shots)
    fl = 0.0
    if shot.get("cut", True) and t < 0.12:
        fl = 0.22 * (1 - t / 0.12)
    if fx == "flash" or shot.get("sfx") == "boom":
        fl = max(fl, 0.75 * max(0.0, 1 - t / 0.28))
    if fl > 0.01:
        fr = Image.blend(fr, Image.new("RGB", (W, H), (255, 248, 235)), fl)
    st["caps"].draw(fr, shot["t0"] + t)
    return fr


def seg_path(ep_dir, k):
    return os.path.join(ep_dir, "seg", f"shot{k:02d}.mp4")


def render_shot(args):
    ep_dir, k = args
    st = _load(ep_dir)
    shot = st["plan"]["shots"][k]
    img = prep_image(shot["image"], shot.get("grade", "none"), st["plan"].get("palette", "neon"))
    fx = shot.get("fx", "none")
    fxl = Particles(fx, shot["idx"] * 31 + 7, shot["nframes"] / FPS) if fx in Particles.KIND else None
    aur = aurora_layer(shot["idx"]) if fx == "aurora" else None
    out = seg_path(ep_dir, k); tmp = out + f".{os.getpid()}.tmp.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-frames:v", str(shot["nframes"])] + ENC + [tmp], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    t0 = time.time()
    try:
        for f in range(shot["nframes"]):
            p.stdin.write(frame_at(st, shot, img, fxl, aur, f).tobytes())
        p.stdin.close()
    except BrokenPipeError:
        pass
    err = p.stderr.read().decode(errors="ignore"); rc = p.wait()
    if rc:
        raise RuntimeError(f"ffmpeg failed on shot {k + 1}: {err[-600:]}")
    os.replace(tmp, out); open(out + ".done", "w").write(str(shot["nframes"]))
    return k, shot["nframes"], round(time.time() - t0, 1)


def render_all(ep_dir, budget_end=None, workers=None):
    """Render every missing shot segment. Returns the number still missing (0 = done)."""
    os.makedirs(os.path.join(ep_dir, "seg"), exist_ok=True)
    plan = json.load(open(os.path.join(ep_dir, "shots.json")))
    todo = [k for k in range(len(plan["shots"])) if not os.path.exists(seg_path(ep_dir, k) + ".done")]
    if todo:
        workers = workers or max(1, os.cpu_count() or 1)
        with mp.get_context("fork").Pool(workers) as pool:
            pending = []
            for k in todo:
                if budget_end and time.time() > budget_end:
                    break
                pending.append(pool.apply_async(render_shot, ((ep_dir, k),)))
                while len([r for r in pending if not r.ready()]) >= workers:
                    time.sleep(0.1)
                    if budget_end and time.time() > budget_end:
                        break
            for r in pending:
                k, n, sec = r.get()
                log.info("shot %d rendered (%d frames, %.1fs)", k + 1, n, sec)
    return len([k for k in range(len(plan["shots"])) if not os.path.exists(seg_path(ep_dir, k) + ".done")])


def mux(ep_dir, audio_path):
    plan = json.load(open(os.path.join(ep_dir, "shots.json")))
    lst = os.path.join(ep_dir, "seg", "list.txt")
    open(lst, "w").write("".join(f"file '{seg_path(ep_dir, k)}'\n" for k in range(len(plan["shots"]))))
    vid = os.path.join(ep_dir, "seg", "video_only.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vid])
    final = os.path.join(ep_dir, "final.mp4")
    tmp = os.path.join(tempfile.gettempdir(), f"short_final_{os.getpid()}.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-i", vid, "-i", audio_path, "-map", "0:v", "-map", "1:a", "-c", "copy", "-shortest",
         "-movflags", "+faststart", tmp])
    shutil.copy(tmp, final + ".part"); os.replace(final + ".part", final); os.remove(tmp)
    log.info("short final.mp4 written (%.1f s)", ffprobe_duration(final))
    return final
