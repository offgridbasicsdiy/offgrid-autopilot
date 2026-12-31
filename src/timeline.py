"""Scene timing (from the narration audio), word-accurate cue timing, captions (SRT) and chapters."""
import bisect
import json
import os
import re

from .config import ffprobe_duration

PAD = 0.35   # silence before and after each scene's narration
FPS = 30
XFADE = 0.5  # crossfade between scenes


def build(script, adir):
    t, scenes = 0.0, []
    for i, sc in enumerate(script["scenes"], 1):
        a = ffprobe_duration(os.path.join(adir, f"scene{i:02d}.mp3"))
        if a <= 0.5:
            raise RuntimeError(f"scene {i} has no audio")
        slot = PAD + a + PAD
        scenes.append(dict(index=i, start=round(t, 3), audio=a, slot=slot, chapter=sc.get("chapter")))
        t += slot
    bounds = [round(s["start"] * FPS) for s in scenes] + [round(t * FPS)]
    for k, s in enumerate(scenes):
        s["frames"] = bounds[k + 1] - bounds[k]
    return dict(pad=PAD, fps=FPS, total=t, scenes=scenes, xfade_frames=int(XFADE * FPS))


def _norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower())


def char_timer(narration, audio, words_path):
    """Returns f(char_index) -> seconds from narration start. Uses edge-tts word boundaries when present
    (anchors matched word-by-word), else character-proportional timing."""
    n = max(len(narration), 1)
    anchors = [(0, 0.0)]
    if words_path and os.path.exists(words_path):
        try:
            bwords = json.load(open(words_path))
        except Exception:
            bwords = []
        toks = [(m.start(), _norm(m.group(0))) for m in re.finditer(r"\S+", narration)]
        j = 0
        for ci, tok in toks:
            if not tok:
                continue
            for k in range(j, min(j + 4, len(bwords))):
                if _norm(bwords[k][0]) == tok or (len(tok) > 3 and _norm(bwords[k][0]).startswith(tok[:4])):
                    if bwords[k][1] >= anchors[-1][1]:
                        anchors.append((ci, float(bwords[k][1])))
                    j = k + 1
                    break
    anchors.append((n, audio))
    if len(anchors) < max(4, len(narration.split()) // 4):  # alignment too weak: proportional
        anchors = [(0, 0.0), (n, audio)]
    xs = [a[0] for a in anchors]; ys = [a[1] for a in anchors]

    def f(ci):
        k = bisect.bisect_right(xs, ci) - 1
        k = max(0, min(k, len(xs) - 2))
        x0, x1, y0, y1 = xs[k], xs[k + 1], ys[k], ys[k + 1]
        return y0 if x1 == x0 else y0 + (y1 - y0) * (ci - x0) / (x1 - x0)
    return f


def ts(t, srt=True):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}" if srt else (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}")


def _chunks(text, maxc=84):
    out = []
    for s in re.split(r"(?<=[.!?])\s+", text.strip()):
        cur = ""
        for w in s.split():
            if cur and len(cur) + 1 + len(w) > maxc:
                out.append(cur); cur = w
            else:
                cur = (cur + " " + w).strip()
        if cur:
            out.append(cur)
    merged = []
    for c in out:
        if merged and len(merged[-1]) + 1 + len(c) <= maxc and len(c) < 25:
            merged[-1] += " " + c
        else:
            merged.append(c)
    return merged


def _wrap2(c, width=42):
    if len(c) <= width:
        return c
    words = c.split(); best = None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        if best is None or max(len(a), len(b)) < best[0]:
            best = (max(len(a), len(b)), a, b)
    return best[1] + "\n" + best[2]


def captions(script, tl, adir):
    out, n = [], 1
    for sc, s in zip(script["scenes"], tl["scenes"]):
        timer = char_timer(sc["narration"], s["audio"], os.path.join(adir, f"scene{s['index']:02d}.words.json"))
        pos = 0
        chunks = _chunks(sc["narration"])
        for k, c in enumerate(chunks):
            ci = sc["narration"].find(c.split()[0], pos)
            ci = pos if ci < 0 else ci
            end_ci = ci + len(c)
            t0 = s["start"] + tl["pad"] + timer(ci)
            t1 = s["start"] + tl["pad"] + (timer(min(end_ci, len(sc["narration"]))) if k < len(chunks) - 1 else s["audio"])
            out.append(f"{n}\n{ts(t0)} --> {ts(max(t1 - 0.02, t0 + 0.3))}\n{_wrap2(c)}\n"); n += 1
            pos = end_ci
    return "\n".join(out)


def chapters(script, tl):
    """YouTube chapters: first at 0:00, each >= 10 s apart."""
    ch = []
    for sc, s in zip(script["scenes"], tl["scenes"]):
        if sc.get("chapter"):
            st = 0.0 if not ch else s["start"]
            if ch and st - ch[-1][0] < 10:
                continue
            ch.append((st, sc["chapter"]))
    return ch
