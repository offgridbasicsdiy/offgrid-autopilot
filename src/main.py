"""Off-Grid Basics Autopilot: topic -> research -> script -> voice -> photos -> animation render -> QC -> YouTube.

Two products:
  run    the long "3 ways" video (Mon/Wed/Fri)
  short  a vertical "What if…" science Short (Tue/Thu/Sat/Sun)
  auto   picks by today's weekday in Mountain time (Mon/Wed/Fri -> run, other days -> short)

Usage:
  python -m src.main run                 # the real thing (GitHub Actions runs this)
  python -m src.main run --dry-run       # everything except the upload
  python -m src.main run --mock [--short] [--budget 90] [--offline-photos]
                                         # built-in sample script, no API keys, never uploads
  python -m src.main short [--mock] [--dry-run] [--images auto|sd|fallback] [--budget 90]
Every stage is resumable: re-running the same command continues where it stopped.
Exit codes: 0 done, 1 failed (error written to out/error.md), 3 render budget hit (run again to continue).
"""
import argparse
import json
import os
import shutil
import sys
import traceback

from .config import OUT, load_config, log, save_json, setup_logging, slugify

STAGE = {"name": "start"}
USAGE = {}  # Gemini requests per day, shared with the Shorts product via published.json


def stage(name):
    STAGE["name"] = name
    log.info("== %s ==", name)


def get_script(args, cfg, topic, prev_ep, ep_dir):
    from .schema import validate
    path = os.path.join(ep_dir, "script.json")
    if os.path.exists(path):
        return json.load(open(path))
    if args.mock:
        from .mock import sample_script
        script, probs = validate(sample_script(args.short), full=not args.short)
        if probs:
            raise RuntimeError("built-in sample script failed validation: " + "; ".join(probs))
        script["research_grounded"] = False
    else:
        from .gemini import Gemini
        from .research import research
        from .script import write_script
        g = cfg["gemini"]
        gem = Gemini(max_retries=g.get("max_retries", 4), temperature=g.get("temperature", 0.7),
                     usage=USAGE, daily_cap=g.get("daily_request_cap", 15))
        stage("research")
        notes = research(gem, topic, cfg)
        save_json(os.path.join(ep_dir, "research.json"), notes)
        stage("script")
        script = write_script(gem, topic, notes, prev_ep, cfg)
        if notes.get("sources"):
            have = " ".join(script.get("sources", []))
            script["sources"] = script.get("sources", []) + [f"{s['title']} - {s['url']}" for s in notes["sources"][:10] if s["url"] not in have]
        log.info("Gemini requests used for this video: %d", gem.calls)
    script["series_name"] = topic["series_name"]
    script["series_tag"] = f"SERIES {topic['series_number']} • EPISODE {topic['episode']}"
    save_json(path, script)
    return script


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "short", "auto"])
    ap.add_argument("--dry-run", action="store_true", help="render but do not upload")
    ap.add_argument("--mock", action="store_true", help="use the built-in sample script (implies --dry-run)")
    ap.add_argument("--short", action="store_true", help="with --mock: ~90 s sample instead of the full episode")
    ap.add_argument("--budget", type=float, default=None, help="stop starting new render chunks after N seconds (exit 3)")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--offline-photos", action="store_true", help="skip photo downloads (drawn icons instead)")
    ap.add_argument("--fresh", action="store_true", help="delete previous work for this episode first")
    ap.add_argument("--images", choices=["auto", "sd", "fallback"], default=None,
                    help="Shorts only: auto (model if installed, else drawn), sd (model, fail if broken), fallback (drawn only)")
    args = ap.parse_args(argv)
    if args.cmd == "auto":
        args.cmd = product_for_today()
        log.info("auto: today is a %s day", "long-video" if args.cmd == "run" else "Short")
    setup_logging()
    if args.mock:
        args.dry_run = True
    os.makedirs(OUT, exist_ok=True)
    for stale in ("error.md", "result.json"):
        if os.path.exists(os.path.join(OUT, stale)):
            os.remove(os.path.join(OUT, stale))
    try:
        return _run(args)
    except SystemExit:
        raise
    except Exception as e:  # noqa
        tb = traceback.format_exc()
        log.error("FAILED during %s: %s", STAGE["name"], e)
        with open(os.path.join(OUT, "error.md"), "w") as f:
            f.write(f"### Off-Grid Basics Autopilot failed during: `{STAGE['name']}`\n\nNothing was uploaded.\n\n"
                    f"**Error:** {str(e)[:1500]}\n\n<details><summary>Technical details</summary>\n\n```\n{tb[-6000:]}\n```\n</details>\n")
        return 1


def product_for_today(now=None):
    """Mon/Wed/Fri -> long video ("run"); Tue/Thu/Sat/Sun -> Short. Uses Mountain time (the channel's home)."""
    import datetime
    try:
        from zoneinfo import ZoneInfo
        now = now or datetime.datetime.now(ZoneInfo("America/Denver"))
    except Exception:  # noqa
        now = now or datetime.datetime.utcnow() - datetime.timedelta(hours=7)
    return "run" if now.weekday() in (0, 2, 4) else "short"


def _run(args):
    from . import topics as T
    cfg = load_config()
    if args.cmd == "short":
        from .shorts.pipeline import run_short
        return run_short(args, cfg, stage)
    stage("pick topic")
    if args.mock:
        from .mock import TOPIC
        topic, tq, pub = dict(TOPIC), None, T.load_published()
    else:
        tq, pub = T.load_topics(), T.load_published()
        USAGE.clear(); USAGE.update(pub.get("gemini_requests") or {}); pub["gemini_requests"] = USAGE
        topic = T.next_topic(tq)
        if topic is None:
            stage("plan next series")
            from .gemini import Gemini
            tq = T.plan_next_series(Gemini(usage=USAGE, daily_cap=cfg["gemini"].get("daily_request_cap", 15)), cfg, tq, pub)
            T.save_topics(tq)
            topic = T.next_topic(tq)
        cs = tq.get("current_series") or {}
        topic.setdefault("playlist_title", cs.get("playlist_title") if cs.get("number") == topic["series_number"] else topic["series_name"])
    log.info("episode: Series %s ep %s: %s", topic["series_number"], topic["episode"], topic.get("title_hint"))
    ep_dir = os.path.join(OUT, ("mock-short-" if args.short and args.mock else "mock-" if args.mock else "") +
                          f"s{topic['series_number']}e{topic['episode']}-" + slugify(topic.get("title_hint", ""), 40))
    if args.fresh and os.path.exists(ep_dir):
        shutil.rmtree(ep_dir)
    os.makedirs(ep_dir, exist_ok=True)
    save_json(os.path.join(ep_dir, "topic.json"), topic)
    prev_ep = T.previous_episode(pub, topic)

    try:
        script = get_script(args, cfg, topic, prev_ep, ep_dir)
    finally:
        if not args.mock and USAGE:
            from .config import PUBLISHED_PATH
            from .gemini import prune_usage
            prune_usage(USAGE); save_json(PUBLISHED_PATH, pub)

    stage("voice")
    from .tts import synthesize
    engine = synthesize(script, os.path.join(ep_dir, "audio"), cfg)

    stage("photos")
    from .photos import fetch_photos
    from .schema import collect_photo_queries
    photos = fetch_photos(collect_photo_queries(script), os.path.join(ep_dir, "photos"), cfg["photos"]["order"], offline=args.offline_photos)

    stage("timeline + captions")
    from . import timeline as TL
    tl = TL.build(script, os.path.join(ep_dir, "audio"))
    save_json(os.path.join(ep_dir, "timeline.json"), tl)
    open(os.path.join(ep_dir, "captions.srt"), "w").write(TL.captions(script, tl, os.path.join(ep_dir, "audio")))
    log.info("runtime %.1f s, %d scenes", tl["total"], len(tl["scenes"]))

    stage("render")
    from . import render as R
    if not os.path.exists(os.path.join(ep_dir, "final.mp4")):
        left = R.render_video(ep_dir, budget=args.budget, workers=args.workers)
        if left:
            log.info("render budget reached, %d chunks left; run the same command again", left)
            return 3
        stage("audio + mux")
        R.build_audio(ep_dir, cfg["video"]["loudness_lufs"])
        R.mux(ep_dir)

    stage("thumbnail + metadata")
    from .thumbnail import make_thumbnail
    from .metadata import build_metadata
    make_thumbnail(script, photos, os.path.join(ep_dir, "thumbnail.png"))
    pl_id = (pub.get("playlists") or {}).get(topic.get("playlist_title") or topic["series_name"])
    meta = build_metadata(script, tl, photos, topic, prev_ep, f"https://www.youtube.com/playlist?list={pl_id}" if pl_id else None, engine, cfg)
    save_json(os.path.join(ep_dir, "metadata.json"), meta)
    open(os.path.join(ep_dir, "description.txt"), "w").write(meta["title"] + "\n\n" + meta["description"] + "\n\nTAGS: " + ", ".join(meta["tags"]))
    open(os.path.join(ep_dir, "fb_post.txt"), "w").write(meta["fb_post"] + "\n")

    stage("quality check")
    from .qc import run_qc
    qc = run_qc(ep_dir, script, tl, cfg, short_ok=args.short)
    log.info("QC: %s", json.dumps(qc))
    if not qc["ok"]:
        raise RuntimeError("quality check failed, not uploading: " + "; ".join(qc["errors"]))

    result = dict(title=meta["title"], ep_dir=ep_dir, dry_run=args.dry_run, qc=qc["info"])
    if not args.dry_run:
        stage("upload")
        from .upload import publish
        res = publish(ep_dir, meta, topic, cfg, pub.get("playlists"))
        result.update(res, url=f"https://youtu.be/{res['video_id']}")
        with open(os.path.join(ep_dir, "fb_post.txt"), "w") as f:
            f.write(meta["fb_post"] + f"\n\n▶️ {result['url']}\n")
        stage("facebook")
        from .facebook import post_video
        result.update(post_video(os.path.join(ep_dir, "final.mp4"), meta["title"], meta["fb_post"] + f"\n\n▶️ Watch on YouTube: {result['url']}", cfg))
        stage("save state")
        T.mark_published(tq, pub, topic, res)
        log.info("PUBLISHED %s (%s)%s", result["url"], res["privacy"], f", goes public {res['publish_at']}" if res.get("publish_at") else "")
    # artifact folder for GitHub (mp4 + Facebook text etc.)
    art = os.path.join(OUT, "artifact"); os.makedirs(art, exist_ok=True)
    for f in ("final.mp4", "fb_post.txt", "thumbnail.png", "description.txt", "captions.srt", "script.json"):
        src = os.path.join(ep_dir, f)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(art, f))
    save_json(os.path.join(OUT, "result.json"), result)
    log.info("DONE: %s", json.dumps({k: v for k, v in result.items() if k != "qc"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
