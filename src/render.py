"""Step 5: render the video. Every scene is drawn frame by frame with cairo and piped to ffmpeg in chunks
(parallel across CPU cores, resumable). Crossfades are drawn directly (previous scene's tail blended into the
next scene's first 0.5 s), so the chunks concatenate without re-encoding. Then the narration is loudness
normalised (two-pass loudnorm to -14 LUFS) and muxed."""
import json
import multiprocessing as mp
import os
import re
import shutil
import subprocess
import tempfile
import time

import cairocffi as cairo

from .config import ffprobe_duration, log, run
from .timeline import char_timer

CHUNK = 300  # frames per render unit (10 s)
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-g", "60", "-r", "30"]

_state = {}


def _load(ep_dir):
    if _state.get("dir") == ep_dir:
        return _state
    from .visuals.templates import Scene
    script = json.load(open(os.path.join(ep_dir, "script.json")))
    tl = json.load(open(os.path.join(ep_dir, "timeline.json")))
    pj = os.path.join(ep_dir, "photos", "photos.json")
    photos = json.load(open(pj)) if os.path.exists(pj) else {}
    ep = dict(series_name=script.get("series_name", ""), series_tag=script.get("series_tag", ""))
    scenes = []
    for sc, s in zip(script["scenes"], tl["scenes"]):
        timer = char_timer(sc["narration"], s["audio"], os.path.join(ep_dir, "audio", f"scene{s['index']:02d}.words.json"))
        scenes.append(Scene(sc, s["audio"], tl["pad"], s["frames"] / tl["fps"], timer, photos, ep, s["index"]))
    _state.clear(); _state.update(dir=ep_dir, script=script, tl=tl, scenes=scenes)
    return _state


def units(tl):
    out = []
    for k, s in enumerate(tl["scenes"]):
        for part, f0 in enumerate(range(0, s["frames"], CHUNK)):
            out.append((k, part, f0, min(CHUNK, s["frames"] - f0)))
    return out


def _seg_path(ep_dir, k, part):
    return os.path.join(ep_dir, "seg", f"s{k + 1:02d}_p{part:02d}.mp4")


def count_frames(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        return int(r.stdout.decode().strip())
    except ValueError:
        return -1


def render_unit(args):
    ep_dir, (k, part, f0, n) = args
    from .visuals.lib import W, H
    from .visuals.templates import draw_frame
    st = _load(ep_dir); S = st["scenes"][k]; fps = st["tl"]["fps"]; xfr = st["tl"]["xfade_frames"]
    prev = st["scenes"][k - 1] if k > 0 else None
    out = _seg_path(ep_dir, k, part); tmp = f"{out}.{os.getpid()}.tmp.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                          "-frames:v", str(n)] + ENC + [tmp], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); ctx = cairo.Context(surf)
    aux = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H) if prev else None
    t0 = time.time()
    try:
        for f in range(f0, f0 + n):
            t = f / fps
            draw_frame(ctx, t, S)
            if prev is not None and f < xfr:
                actx = cairo.Context(aux); draw_frame(actx, prev.slot + t, prev)
                ctx.save(); ctx.set_source_surface(aux, 0, 0); ctx.paint_with_alpha(1 - (f + 1) / (xfr + 1)); ctx.restore()
            surf.flush(); p.stdin.write(bytes(surf.get_data()))
        p.stdin.close()
    except BrokenPipeError:
        pass
    err = p.stderr.read().decode(errors="ignore"); rc = p.wait()
    if rc:
        raise RuntimeError(f"ffmpeg failed on scene {k + 1} part {part}: {err[-800:]}")
    got = count_frames(tmp)
    if got != n:
        raise RuntimeError(f"scene {k + 1} part {part}: encoded {got} frames, expected {n}")
    os.replace(tmp, out); open(out + ".done", "w").write(str(n))
    return k, part, n, round(time.time() - t0, 1)


def render_video(ep_dir, budget=None, workers=None, only=None):
    """Render all (or remaining) units. budget = seconds after which no NEW unit starts (for short sandboxes).
    Returns number of units still missing."""
    os.makedirs(os.path.join(ep_dir, "seg"), exist_ok=True)
    tl = json.load(open(os.path.join(ep_dir, "timeline.json")))
    todo = [u for u in units(tl) if not os.path.exists(_seg_path(ep_dir, u[0], u[1]) + ".done") and (only is None or u[0] + 1 in only)]
    if not todo:
        return 0
    workers = workers or max(1, os.cpu_count() or 1)
    t0 = time.time(); started = 0
    ctxmp = mp.get_context("fork")
    with ctxmp.Pool(workers) as pool:
        pending = []
        it = iter(todo)
        for u in it:
            if budget and time.time() - t0 > budget:
                break
            pending.append(pool.apply_async(render_unit, ((ep_dir, u),))); started += 1
            while len([r for r in pending if not r.ready()]) >= workers:
                time.sleep(0.2)
                if budget and time.time() - t0 > budget:
                    break
        for r in pending:
            k, part, n, sec = r.get()
            log.info("rendered scene %d part %d (%d frames, %.1fs)", k + 1, part, n, sec)
    return len([u for u in units(tl) if not os.path.exists(_seg_path(ep_dir, u[0], u[1]) + ".done")])


def build_audio(ep_dir, loudness=-14.0):
    tl = json.load(open(os.path.join(ep_dir, "timeline.json")))
    adir, sdir = os.path.join(ep_dir, "audio"), os.path.join(ep_dir, "seg")
    os.makedirs(sdir, exist_ok=True)
    lst = []
    for s in tl["scenes"]:
        d = s["frames"] / tl["fps"]; out = os.path.join(sdir, f"a{s['index']:02d}.wav")
        run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(adir, f"scene{s['index']:02d}.mp3"), "-af",
             f"aresample=48000,aformat=channel_layouts=stereo,adelay={int(tl['pad'] * 1000)}:all=1,apad", "-t", f"{d:.6f}",
             "-c:a", "pcm_s16le", out])
        lst.append(f"file '{out}'")
    open(os.path.join(sdir, "alist.txt"), "w").write("\n".join(lst) + "\n")
    voice = os.path.join(sdir, "voice.wav")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(sdir, "alist.txt"), "-c", "copy", voice])
    # two-pass loudnorm
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", voice, "-af", f"loudnorm=I={loudness}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                       stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr.decode(errors="ignore"), re.S)
    af = f"loudnorm=I={loudness}:TP=-1.5:LRA=11"
    if m:
        j = json.loads(m.group(0))
        af += (f":measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
               f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    out = os.path.join(sdir, "voice_norm.m4a")
    run(["ffmpeg", "-y", "-v", "error", "-i", voice, "-af", af + ",aresample=48000", "-c:a", "aac", "-b:a", "160k", out])
    return out


def mux(ep_dir):
    tl = json.load(open(os.path.join(ep_dir, "timeline.json")))
    sdir = os.path.join(ep_dir, "seg")
    missing = [u for u in units(tl) if not os.path.exists(_seg_path(ep_dir, u[0], u[1]) + ".done")]
    if missing:
        raise RuntimeError(f"{len(missing)} video chunks not rendered")
    lst = os.path.join(sdir, "vlist.txt")
    open(lst, "w").write("".join(f"file '{_seg_path(ep_dir, k, part)}'\n" for k, part, _, _ in units(tl)))
    vid = os.path.join(sdir, "video_only.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", vid])
    want = sum(s["frames"] for s in tl["scenes"])
    got = count_frames(vid)
    if got != want:  # a damaged chunk: find it, delete it so the next run re-renders it
        bad = [u for u in units(tl) if count_frames(_seg_path(ep_dir, u[0], u[1])) != u[3]]
        for k, part, _, _ in bad:
            for ext in ("", ".done"):
                p = _seg_path(ep_dir, k, part) + ext
                if os.path.exists(p): os.remove(p)
        raise RuntimeError(f"joined video has {got} frames, expected {want}; removed damaged chunks {[(k + 1, p) for k, p, _, _ in bad]}, run again")
    aud = os.path.join(sdir, "voice_norm.m4a")
    if not os.path.exists(aud):
        aud = build_audio(ep_dir)
    final = os.path.join(ep_dir, "final.mp4")
    # write on local disk first (faststart rewrites the file; some network filesystems dislike that), then move
    tmp = os.path.join(tempfile.gettempdir(), f"autopilot_final_{os.getpid()}.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-i", vid, "-i", aud, "-map", "0:v", "-map", "1:a", "-c", "copy", "-shortest",
         "-movflags", "+faststart", tmp])
    shutil.copy(tmp, final + ".part"); os.replace(final + ".part", final); os.remove(tmp)
    log.info("final.mp4 written (%.1f s)", ffprobe_duration(final))
    return final


def preview_frames(ep_dir, out_dir, at=(0.5,), scenes=None):
    """Write PNG stills of chosen scenes at fractions of their length (for checking the look)."""
    from .visuals.lib import W, H
    from .visuals.templates import draw_frame
    st = _load(ep_dir); os.makedirs(out_dir, exist_ok=True); paths = []
    for k, S in enumerate(st["scenes"]):
        if scenes and k + 1 not in scenes:
            continue
        for f in at:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); draw_frame(cairo.Context(surf), S.slot * f, S)
            p = os.path.join(out_dir, f"scene{k + 1:02d}_{S.tpl}_{int(f * 100):02d}.png"); surf.write_to_png(p); paths.append(p)
    return paths
