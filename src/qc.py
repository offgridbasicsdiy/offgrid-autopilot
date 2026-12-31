"""Quality check before upload: length, 1920x1080 @ 30 fps, loudness about -14 LUFS, audio present,
no empty/blank scenes, thumbnail and captions exist. Any failure blocks the upload."""
import json
import os
import re
import subprocess

from PIL import Image, ImageStat


def _probe(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    return json.loads(out)


def loudness(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                       stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr.decode(errors="ignore"))
    return float(m[-1]) if m else None


def frame_std(path, t):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=320:180",
                        "-f", "image2pipe", "-vcodec", "png", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if not r.stdout:
        return 0.0
    import io
    im = Image.open(io.BytesIO(r.stdout)).convert("L")
    return ImageStat.Stat(im).stddev[0]


def run_qc(ep_dir, script, tl, cfg, short_ok=False):
    v = cfg["video"]; final = os.path.join(ep_dir, "final.mp4")
    errors, info = [], {}
    if not os.path.exists(final):
        return dict(ok=False, errors=["final.mp4 missing"], info={})
    pr = _probe(final)
    vs = [s for s in pr["streams"] if s["codec_type"] == "video"]
    aus = [s for s in pr["streams"] if s["codec_type"] == "audio"]
    dur = float(pr["format"]["duration"]); info["duration_s"] = round(dur, 1)
    lo, hi = (0.5, 12) if short_ok else (v["min_minutes"], v["max_minutes"])
    if not (lo * 60 <= dur <= hi * 60):
        errors.append(f"duration {dur / 60:.1f} min outside {lo}-{hi} min")
    if not vs:
        errors.append("no video stream")
    else:
        w, h = vs[0]["width"], vs[0]["height"]; num, den = vs[0]["r_frame_rate"].split("/"); fps = float(num) / float(den)
        info.update(width=w, height=h, fps=round(fps, 2))
        if (w, h) != (1920, 1080): errors.append(f"resolution {w}x{h}, expected 1920x1080")
        if abs(fps - 30) > 0.05: errors.append(f"frame rate {fps:.2f}, expected 30")
    if not aus:
        errors.append("no audio stream")
    else:
        L = loudness(final); info["loudness_lufs"] = L
        if L is None or abs(L - v["loudness_lufs"]) > 1.5:
            errors.append(f"loudness {L} LUFS, expected {v['loudness_lufs']} ±1.5")
    blank = []
    for s in tl["scenes"]:
        if s["audio"] < 1.0:
            errors.append(f"scene {s['index']} narration under 1 s")
        mid = s["start"] + s["frames"] / 60
        sd = frame_std(final, min(mid, dur - 0.1))
        if sd < 6:
            blank.append(s["index"])
    if blank:
        errors.append(f"scenes look blank/flat: {blank}")
    for sc in script["scenes"]:
        if len(sc["narration"].split()) < 4:
            errors.append("a scene has (almost) no narration")
    for f in ("thumbnail.png", "captions.srt"):
        if not os.path.exists(os.path.join(ep_dir, f)) or os.path.getsize(os.path.join(ep_dir, f)) == 0:
            errors.append(f"{f} missing")
    res = dict(ok=not errors, errors=errors, info=info)
    json.dump(res, open(os.path.join(ep_dir, "qc.json"), "w"), indent=1)
    return res
