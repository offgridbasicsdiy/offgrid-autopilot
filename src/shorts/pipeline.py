"""Shorts pipeline: topic -> research -> script -> fact-check -> sources check -> voice -> images -> shot plan ->
render -> music/SFX mix -> loudness -> mux -> captions + metadata -> QC -> upload (unless dry run) -> log.

Every stage writes its result into out/short-<slug>/ and is skipped when it already exists, so a run that stops
(--budget, or a crash) continues where it left off when started again with the same arguments.
"""
import json
import os
import shutil
import time

from ..config import OUT, PUBLISHED_PATH, log, save_json, slugify
from . import topics as ST

FPS = 30


class BudgetHit(Exception):
    pass


# ------------------------------------------------------------------ plan
def plan_shots(script, vt, image_paths, cfg):
    sh = cfg["shorts"]
    lead, tail = sh.get("lead_in", 0.05), sh.get("tail", 0.8)
    split_over = sh.get("split_shots_over", 3.6)
    beats = script["beats"]
    total = vt["voice_len"] + lead + tail
    starts = [0.0] + [max(0.0, vt["spans"][k][0] + lead - 0.06) for k in range(1, len(beats))]
    words = [dict(w, t=round(w["t"] + lead, 3)) for w in vt["words"]]
    shots = []
    for k, b in enumerate(beats):
        t0, t1 = starts[k], (starts[k + 1] if k + 1 < len(beats) else total)
        cuts = [t0]
        if t1 - t0 > split_over:  # long beat: second framing of the same image, cut on the word nearest the middle
            mid = (t0 + t1) / 2
            cand = [w["t"] - 0.04 for w in words if w["beat"] == k and t0 + 1.2 < w["t"] < t1 - 1.2]
            cuts.append(min(cand, key=lambda x: abs(x - mid)) if cand else mid)
        cuts.append(t1)
        for j in range(len(cuts) - 1):
            shots.append(dict(beat=k, sub=j, t0=cuts[j], t1=cuts[j + 1], image=image_paths[k], motion=b["motion"] if j == 0 else
                              {"push_in": "pull_out", "pull_out": "push_in", "pan_left": "pan_right", "pan_right": "pan_left",
                               "pan_up": "pan_down", "pan_down": "pan_up"}.get(b["motion"], "push_in"),
                              fx=b["fx"], sfx=b["sfx"] if j == 0 else "none", grade=b["grade"], cut=True))
    # frame-exact boundaries
    for i, s in enumerate(shots):
        f0 = round(s["t0"] * FPS); f1 = round(s["t1"] * FPS) if i + 1 < len(shots) else round(total * FPS)
        s.update(idx=i + 1, f0=f0, nframes=max(1, f1 - f0), t0=f0 / FPS)
    shots[0]["cut"] = False
    from .render import attach_punct, caption_groups
    caps = caption_groups(attach_punct(words, beats), sh.get("caption_words", 2), sh.get("caption_chars", 14))
    return dict(shots=shots, captions=caps, total=round(sum(s["nframes"] for s in shots) / FPS, 3), lead=lead,
                palette=script.get("palette", "neon"), caption_size=sh.get("caption_size", 112), caption_y=sh.get("caption_y", 0.60))


def srt(script, vt, lead):
    def ts(t):
        ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    out = []
    for i, (b, (a, z)) in enumerate(zip(script["beats"], vt["spans"]), 1):
        out.append(f"{i}\n{ts(a + lead)} --> {ts(z + lead)}\n{b['text']}\n")
    return "\n".join(out)


# ------------------------------------------------------------------ metadata
def metadata(script, cfg, images_engine, voice_engine, playlist_url=None):
    sh = cfg["shorts"]
    title = script["title"].strip().rstrip(".")
    if "#shorts" not in title.lower():
        title = (title[:100 - 8] + " #Shorts")
    lines = [script.get("summary") or script["hook"], ""]
    if script.get("sources"):
        lines.append("📚 Sources")
        lines += [f"• {s['title']} - {s['url']}" for s in script["sources"][:8]]
        lines.append("")
    img = {"sd-turbo": "AI-generated illustrations (Stable Diffusion Turbo, run locally)", "drawn": "code-drawn illustrations",
           "mixed": "AI-generated (Stable Diffusion Turbo) and code-drawn illustrations"}.get(images_engine, "illustrations")
    lines += [f"🤖 Made with an AI voice ({voice_engine.split(' ')[0]}), an AI-written script checked by a second AI fact-check pass, {img}, "
              "and computer-generated music and sound effects.",
              "Scenarios are simplified and numbers are rounded estimates; see the sources above.", ""]
    if playlist_url:
        lines.append(f"▶ More What If… stories: {playlist_url}")
    lines += [f"🔧 Off-grid how-to videos every Mon/Wed/Fri: {cfg['channel'].get('handle', '@offgridbasicsdiy')}", "",
              " ".join(sh.get("hashtags", ["#Shorts", "#science", "#whatif"]))]
    desc = "\n".join(lines).replace("<", "‹").replace(">", "›")
    while len(desc.encode("utf-8")) > 4900:
        desc = desc[:-200].rstrip() + "…"
    tags, total = [], 0
    for t in script.get("tags", []) + ["what if", "science", "shorts", "off grid basics"]:
        t = t.replace("<", "").replace(">", "").strip()
        if t and t.lower() not in [x.lower() for x in tags] and total + len(t) + 3 <= 480:
            tags.append(t); total += len(t) + 3
    return dict(title=title.replace("<", "").replace(">", "")[:100], description=desc, tags=tags,
                pinned_comment=script.get("pinned_comment", ""))


# ------------------------------------------------------------------ QC
def qc(ep_dir, script, plan, meta, cfg):
    from ..qc import _probe, frame_std, loudness
    sh = cfg["shorts"]; final = os.path.join(ep_dir, "final.mp4")
    errors, info = [], {}
    pr = _probe(final)
    vs = [s for s in pr["streams"] if s["codec_type"] == "video"]
    aus = [s for s in pr["streams"] if s["codec_type"] == "audio"]
    dur = float(pr["format"]["duration"]); info["duration_s"] = round(dur, 2)
    if not (sh.get("min_seconds", 30) <= dur <= sh.get("max_seconds", 59.5)):
        errors.append(f"duration {dur:.1f} s outside {sh.get('min_seconds', 30)}-{sh.get('max_seconds', 59.5)} s")
    if vs:
        w, h = vs[0]["width"], vs[0]["height"]; n, d = vs[0]["r_frame_rate"].split("/"); fps = float(n) / float(d)
        info.update(width=w, height=h, fps=round(fps, 2))
        if (w, h) != (1080, 1920): errors.append(f"resolution {w}x{h}, expected 1080x1920 (vertical)")
        if abs(fps - 30) > 0.05: errors.append(f"frame rate {fps}")
    else:
        errors.append("no video stream")
    if not aus:
        errors.append("no audio stream")
    else:
        L = loudness(final); info["loudness_lufs"] = L
        if L is None or abs(L - sh.get("loudness_lufs", -14)) > 1.5:
            errors.append(f"loudness {L} LUFS, expected {sh.get('loudness_lufs', -14)} ±1.5")
    flat = [s["idx"] for s in plan["shots"] if frame_std(final, min(s["t0"] + s["nframes"] / FPS / 2, dur - 0.1)) < 5]
    if flat:
        errors.append(f"shots look blank/flat: {flat}")
    gaps = [b - a for a, b in zip([s["t0"] for s in plan["shots"]], [s["t0"] for s in plan["shots"]][1:])]
    info["shots"] = len(plan["shots"]); info["longest_shot_s"] = round(max(gaps + [plan["shots"][-1]["nframes"] / FPS]), 2)
    if not script.get("sources"):
        errors.append("no sources for the description")
    if "#shorts" not in (meta["title"] + meta["description"]).lower():
        errors.append("#Shorts missing")
    if not os.path.exists(os.path.join(ep_dir, "captions.srt")):
        errors.append("captions.srt missing")
    res = dict(ok=not errors, errors=errors, info=info)
    json.dump(res, open(os.path.join(ep_dir, "qc.json"), "w"), indent=1)
    return res


# ------------------------------------------------------------------ main flow
def run_short(args, cfg, stage):
    if not cfg["shorts"].get("enabled", True) and not args.mock:
        log.info("Shorts are turned off in config.yaml (shorts.enabled: false); nothing to do today")
        return 0
    t_start = time.time()
    budget_end = t_start + args.budget if args.budget else None
    from .. import topics as LT
    pub = LT.load_published()
    gem = None

    def gemini():
        nonlocal gem
        if gem is None:
            from ..gemini import Gemini
            g = cfg["gemini"]
            gem = Gemini(max_retries=g.get("max_retries", 4), temperature=g.get("temperature", 0.7),
                         usage=pub.setdefault("gemini_requests", {}), daily_cap=g.get("daily_request_cap", 15))
        return gem

    stage("pick short topic")
    if args.mock:
        from .mock import TOPIC
        q, topic = None, dict(TOPIC)
    else:
        q = ST.load()
        if len(q.get("queue", [])) < cfg["shorts"].get("low_water", 5):
            if ST.refill(q, pub, cfg, gemini()):
                ST.save(q)
        topic = ST.next_topic(q)
        if topic is None:
            raise RuntimeError("the Shorts queue is empty and no new ideas could be generated")
    log.info("short topic: %s", topic["title"])
    ep_dir = os.path.join(OUT, ("mock-" if args.mock else "") + "short-" + slugify(topic["title"], 50))
    if args.fresh and os.path.exists(ep_dir):
        shutil.rmtree(ep_dir)
    os.makedirs(ep_dir, exist_ok=True)

    try:
        return _run(args, cfg, stage, topic, q, pub, gemini, ep_dir, budget_end)
    finally:
        if gem is not None and not args.mock:
            from ..gemini import prune_usage
            prune_usage(pub.get("gemini_requests", {}))
            save_json(PUBLISHED_PATH, pub)
            log.info("Gemini requests this run: %d", gem.calls)


def _run(args, cfg, stage, topic, q, pub, gemini, ep_dir, budget_end):
    from .script import check_sources, fact_check, research, validate, write_script
    sp = os.path.join(ep_dir, "script.json")
    if os.path.exists(sp):
        script = json.load(open(sp))
    elif args.mock:
        from .mock import sample_script
        script, probs = validate(sample_script(), cfg)
        if probs:
            raise RuntimeError("built-in sample Short failed validation: " + "; ".join(probs))
        script["fact_check"] = ["mock script: facts checked by hand against the listed sources"]
    else:
        gem = gemini()
        stage("research")
        notes = research(gem, topic, cfg)
        save_json(os.path.join(ep_dir, "research.json"), notes)
        stage("script")
        script = write_script(gem, topic, notes, cfg)
        save_json(os.path.join(ep_dir, "script_draft.json"), script)
        if cfg["shorts"].get("fact_check", True):
            stage("fact-check")
            script, changes = fact_check(gem, script, notes, cfg)
            script["fact_check"] = changes
        stage("check sources")
        seen, merged = set(), []
        for s in (topic.get("sources") or []) + script.get("sources", []):
            if s.get("url") and s["url"] not in seen:
                seen.add(s["url"]); merged.append(dict(title=s.get("title") or s["url"], url=s["url"]))
        script["sources"] = check_sources(merged)[:8]
        if not script["sources"]:
            raise RuntimeError("no working sources for this Short; not posting it")
    script["topic"] = topic["title"]
    save_json(sp, script)
    log.info("script: %d beats, %d words", len(script["beats"]), script["word_count"])

    stage("voice")
    from .audio import synth_voice
    adir = os.path.join(ep_dir, "audio")
    vt = synth_voice(script["beats"], adir, cfg)
    log.info("voice %.1f s (%s)", vt["voice_len"], vt["engine"])
    if vt["voice_len"] + 0.9 > cfg["shorts"].get("max_seconds", 59.5):
        raise RuntimeError(f"narration is {vt['voice_len']:.1f} s, too long for a Short; not posting")

    stage("images")
    from .images import make_images
    idir = os.path.join(ep_dir, "images")
    engine = "fallback" if args.images == "fallback" else (args.images or None)
    res = make_images(script, idir, cfg, engine=engine, budget_end=budget_end)
    if res["missing"]:
        log.info("time budget reached during image generation (%d left); run the same command again", res["missing"])
        return 3
    paths = [os.path.join(idir, f"shot{i:02d}.png") for i in range(1, len(script["beats"]) + 1)]

    stage("shot plan")
    plan_p = os.path.join(ep_dir, "shots.json")
    if not os.path.exists(plan_p):
        plan = plan_shots(script, vt, paths, cfg)
        save_json(plan_p, plan)
    plan = json.load(open(plan_p))
    open(os.path.join(ep_dir, "captions.srt"), "w").write(srt(script, vt, plan["lead"]))
    log.info("%d shots, %.1f s, %d caption groups", len(plan["shots"]), plan["total"], len(plan["captions"]))

    stage("render")
    from . import render as R
    final = os.path.join(ep_dir, "final.mp4")
    if not os.path.exists(final):
        left = R.render_all(ep_dir, budget_end=budget_end, workers=args.workers)
        if left:
            log.info("time budget reached during render (%d shots left); run the same command again", left)
            return 3
        stage("music + sfx + mix")
        from .audio import build_mix, loudnorm
        vt2 = dict(vt, lead=plan["lead"])
        stats = build_mix(ep_dir, vt2, plan["shots"], plan["total"], cfg, seed=script.get("seed", 1), palette=plan["palette"])
        log.info("mix: %s", json.dumps(stats))
        aud = loudnorm(os.path.join(adir, "mix.wav"), os.path.join(adir, "mix_norm.m4a"), cfg["shorts"].get("loudness_lufs", -14))
        stage("mux")
        R.mux(ep_dir, aud)

    stage("metadata")
    pl_title = cfg["shorts"].get("playlist_title", "What If…")
    pl_id = (pub.get("playlists") or {}).get(pl_title)
    meta = metadata(script, cfg, res["engine"], vt["engine"], f"https://www.youtube.com/playlist?list={pl_id}" if pl_id else None)
    save_json(os.path.join(ep_dir, "metadata.json"), meta)
    open(os.path.join(ep_dir, "description.txt"), "w").write(meta["title"] + "\n\n" + meta["description"] + "\n\nTAGS: " + ", ".join(meta["tags"]))

    stage("quality check")
    qres = qc(ep_dir, script, plan, meta, cfg)
    log.info("QC: %s", json.dumps(qres))
    if not qres["ok"]:
        raise RuntimeError("quality check failed, not uploading: " + "; ".join(qres["errors"]))

    result = dict(product="short", title=meta["title"], ep_dir=ep_dir, dry_run=args.dry_run, qc=qres["info"], images=res["engine"])
    if not args.dry_run:
        stage("upload")
        from ..upload import publish_short
        up = publish_short(ep_dir, meta, cfg, pub.get("playlists"))
        result.update(up, url=f"https://youtube.com/shorts/{up['video_id']}")
        stage("facebook")
        from ..facebook import post_reel
        fb_desc = meta["title"].replace(" #Shorts", "") + "\n\n" + (script.get("summary") or script.get("hook", "")) + \
            f"\n\nFull Short on YouTube: {result['url']}\n\n" + " ".join(h for h in cfg["shorts"].get("hashtags", []) if h.lower() != "#shorts")
        result.update(post_reel(os.path.join(ep_dir, "final.mp4"), fb_desc, cfg))
        stage("save state")
        ST.mark_published(q, pub, topic, dict(up, title=meta["title"], images=res["engine"], playlist_title=pl_title))
        log.info("PUBLISHED %s (%s)", result["url"], up["privacy"])
    art = os.path.join(OUT, "artifact"); os.makedirs(art, exist_ok=True)
    for f in ("final.mp4", "description.txt", "captions.srt", "script.json", "qc.json"):
        if os.path.exists(os.path.join(ep_dir, f)):
            shutil.copy(os.path.join(ep_dir, f), os.path.join(art, f))
    save_json(os.path.join(OUT, "result.json"), result)
    log.info("DONE: %s", json.dumps({k: v for k, v in result.items() if k != "qc"}))
    return 0
