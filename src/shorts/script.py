"""Shorts script: research (1 Gemini call, Google Search grounding when the free tier allows it), the beat script
(1 call, +1 repair at most) and a fact-check pass (1 call) that corrects or softens shaky claims.
Typical cost: 3 Gemini requests per Short.

A script is JSON:
{"title", "hook", "character", "palette", "seed", "beats": [{"text", "image", "scene", "motion", "fx", "sfx", "grade",
 "has_character", "mood"}], "sources": [{"title", "url"}], "tags", "summary", "pinned_comment"}
The narration is the beats' "text" joined in order; one beat = one shot (about 2-3.5 seconds).
"""
import json
import re
import zlib

import requests

from ..config import log
from ..gemini import GeminiError, parse_json
from .scenes import SCENES

MOTIONS = ["push_in", "pull_out", "pan_left", "pan_right", "pan_up", "pan_down", "tilt", "shake"]
FX = ["none", "sparks", "embers", "aurora", "snow", "rain", "ash", "stars", "glitch", "flash", "lightning", "glow", "dust"]
SFX = ["none", "boom", "rumble", "riser", "zap", "glitch", "alarm", "wind", "heartbeat", "shimmer"]
GRADES = ["warm", "cool", "neon", "fire", "night", "toxic", "ice", "none"]
MOODS = ["shocked", "worried", "happy", "neutral", "smug"]
PALETTES = ["fire", "neon", "ice", "toxic", "sunset"]

SYSTEM = """You write narrated YouTube Shorts for the science channel segment "What If…" on Off-Grid Basics (@offgridbasicsdiy).
Style: a fast, gripping mini-story told by an energetic narrator over colorful 3D-cartoon illustrations; a new shot every
2-3 seconds. Science must be accurate and conservative: no invented numbers, no doom exaggeration, real mechanisms.
You answer ONLY with one JSON object."""

RESEARCH_PROMPT = """Research notes for a 50-second YouTube Short: "{title}".
Angle: {angle}
Write compact, accurate notes (max ~350 words): 1) the real mechanism; 2) a believable timeline of what would happen
(first seconds/minutes, first hour, first day, first week, longer), each with the physical reason; 3) 4-6 key numbers that are
well established (with the source for each); 4) one surprising true fact that can be the twist ending (a real historical event,
near miss or measurement is best); 5) common myths to avoid; 6) sources: 3-6 reputable pages (NASA, NOAA, USGS, ESA,
universities, peer-reviewed papers, Wikipedia) as "title - URL". Mark anything uncertain as uncertain."""

SCRIPT_PROMPT = """Write the Short: "{title}"
Angle: {angle}

=== FORMAT ===
- Total narration {min_words}-{max_words} words, split into {min_beats}-{max_beats} beats. One beat = one shot = 5-14 words.
- Beat 1 is the HOOK, under 2 seconds to say, a question or shocking promise ("What if the Sun went dark for a week?").
- Then a TIMELINE: "In the first eight minutes… After an hour… The next day… A week later…" with the real physical reasons.
- Then a TWIST: one surprising TRUE fact (a real historical event, near miss, or measurement) that reframes the story.
- Last beat is a call to follow, short and natural, e.g. "Follow for more what-ifs." (only in the last beat).
- Spoken style for text-to-speech: short punchy sentences, no symbols ("about 18 hours", "minus 1,200", never "~", "%" is ok
  as "percent"), numbers that are easy to say, no emojis, no stage directions.
- Accuracy: only use facts and numbers supported by the research notes. Use "about", "could", "might" for estimates and
  projections. Never present speculation as fact. No fear-mongering.

=== EACH BEAT ===
{{"text": "narration for this shot",
  "image": "one vivid visual description for an image model, 12-30 words: subject, action, setting, lighting. Concrete and
            drawable. ONE main subject (never two suns/planets/people side by side), no text or words in the image,
            no real people or brands",
  "has_character": true/false (true when the recurring cartoon character appears; then frame it as a close-up or
                   medium shot of the character reacting - small far-away faces come out distorted),
  "mood": one of {moods} (character's expression),
  "scene": one of {scenes} (closest simple backdrop, used if image generation fails),
  "motion": one of {motions} (vary it; push_in for tension, pan for reveals, shake for impacts),
  "fx": one of {fx} (particle/overlay effect),
  "sfx": one of {sfx} (boom/rumble on impacts, riser on the beat BEFORE a reveal, zap for electricity, none most of the time),
  "grade": one of {grades}}}

=== OUTPUT JSON ===
{{"title": "<= 60 characters, curiosity-driven, honest, e.g. 'What If a Carrington Solar Storm Hit Today?'",
  "hook": "copy of beat 1 text",
  "character": "short consistent description of ONE recurring cartoon character used in every shot that has a person,
               e.g. 'a cartoon man with a big round head, short brown hair, round glasses and a blue hoodie'",
  "palette": one of {palettes},
  "summary": "1-2 sentence description opener",
  "tags": ["10-15 search tags"],
  "pinned_comment": "a question for viewers",
  "sources": [{{"title": "...", "url": "https://..."}} 2-6 items, taken from the research notes],
  "beats": [ ... ]}}

=== RESEARCH NOTES ===
{notes}
"""

FACTCHECK_PROMPT = """You are a strict science fact-checker. Check this YouTube Short script against established science and the
research notes. For every beat, fix any claim that is wrong, exaggerated, or stated with false certainty (add "about",
"could", "might", or change the number). Keep the same number of beats, the same JSON shape, the same playful style and
roughly the same word count. Keep the hook punchy and the last beat a call to follow. Also check the sources: keep only
reputable ones that support the claims.
Return JSON: {{"verdict": "ok" or "fixed", "changes": ["short list of what you changed"], "script": {{...the full corrected script...}}}}

=== RESEARCH NOTES ===
{notes}

=== SCRIPT ===
{script}
"""

IDEAS_PROMPT = """Suggest {n} NEW ideas for the "What If…" YouTube Shorts series on Off-Grid Basics: dramatic but scientifically
grounded disaster / space / Earth-science scenario stories (e.g. solar superstorms, supervolcanoes, the Moon leaving, the grid going
down for a year, an EMP, ocean currents collapsing, asteroid impacts, magnetic field flip, a year without summer, megadroughts).
Scenarios, not random trivia. Each must be explainable accurately in 50 seconds with real science and have a true twist fact.
Do NOT repeat or closely overlap any of these (already done or queued): {existing}.
Answer JSON only: {{"ideas": [{{"title": "What if …?", "angle": "1-2 sentences: the timeline and the true twist",
"sources": [{{"title": "...", "url": "https://..."}} 2-3 reputable pages]}}]}}"""


def _opts(cfg):
    sh = cfg["shorts"]
    return dict(min_words=sh.get("min_words", 130), max_words=sh.get("max_words", 160), min_beats=sh.get("min_beats", 14),
                max_beats=sh.get("max_beats", 20), moods=", ".join(MOODS), scenes=", ".join(SCENES), motions=", ".join(MOTIONS),
                fx=", ".join(FX), sfx=", ".join(SFX), grades=", ".join(GRADES), palettes=", ".join(PALETTES))


def _pick(v, allowed, default):
    v = str(v or "").strip().lower().replace(" ", "_").replace("-", "_")
    return v if v in allowed else default


def clean_tts(text):
    t = str(text or "").replace("~", "about ").replace("&", "and").replace("°", " degrees").replace("…", "...")
    t = re.sub(r"[*_#<>\[\]{}|\\^`]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def validate(raw, cfg, strict=True):
    """Normalise a script dict. Returns (script, problems). Problems are human-readable strings."""
    sh = cfg["shorts"]
    probs = []
    beats = []
    for i, b in enumerate(raw.get("beats") or [], 1):
        if not isinstance(b, dict):
            continue
        text = clean_tts(b.get("text"))
        if len(text.split()) < 2:
            probs.append(f"beat {i} has almost no narration"); continue
        beats.append(dict(text=text, image=clean_tts(b.get("image")) or text,
                          has_character=bool(b.get("has_character", False)), mood=_pick(b.get("mood"), MOODS, "shocked"),
                          scene=_pick(b.get("scene"), SCENES, "earth_space"), motion=_pick(b.get("motion"), MOTIONS, "push_in"),
                          fx=_pick(b.get("fx"), FX, "none"), sfx=_pick(b.get("sfx"), SFX, "none"), grade=_pick(b.get("grade"), GRADES, "none")))
    words = sum(len(b["text"].split()) for b in beats)
    lo, hi = sh.get("min_words", 130), sh.get("max_words", 160)
    if strict:
        if words < lo - 15: probs.append(f"narration too short: {words} words (need {lo}-{hi})")
        if words > hi + 15: probs.append(f"narration too long: {words} words (need {lo}-{hi})")
        if len(beats) < sh.get("min_beats", 14) - 2: probs.append(f"too few beats: {len(beats)}")
        if len(beats) > sh.get("max_beats", 20) + 4: probs.append(f"too many beats: {len(beats)}")
        if beats and len(beats[0]["text"].split()) > 14: probs.append("hook (beat 1) is too long; keep it under 2 seconds")
        if beats and "follow" not in beats[-1]["text"].lower(): probs.append("last beat must be a call to follow")
    srcs = []
    for s in raw.get("sources") or []:
        if isinstance(s, str):
            m = re.search(r"https?://\S+", s)
            s = dict(title=s.split(" - ")[0].strip() if m else s, url=m.group(0).rstrip(").,") if m else "")
        if isinstance(s, dict) and str(s.get("url", "")).startswith("http"):
            srcs.append(dict(title=str(s.get("title", "")).strip()[:120] or s["url"], url=s["url"].strip()))
    if strict and not srcs:
        probs.append("no sources with URLs")
    title = re.sub(r"\s*#shorts\b", "", str(raw.get("title", "")), flags=re.I).strip().replace("<", "").replace(">", "")
    if strict and not title:
        probs.append("missing title")
    out = dict(title=title[:80], hook=beats[0]["text"] if beats else "", character=clean_tts(raw.get("character")) or
               "a cartoon man with a big round head, short brown hair and a blue hoodie",
               palette=_pick(raw.get("palette"), PALETTES, "neon"), summary=str(raw.get("summary", "")).strip()[:400],
               tags=[str(t).strip()[:40] for t in (raw.get("tags") or []) if str(t).strip()][:20],
               pinned_comment=str(raw.get("pinned_comment", "")).strip()[:300], sources=srcs[:8], beats=beats,
               word_count=words, seed=int(raw.get("seed") or zlib.crc32(title.encode()) % 997 + 1))
    return out, probs


def check_sources(sources, session=None, timeout=12):
    """Drop sources that clearly do not exist (HTTP 404/410). Keep ones we could not reach (network/403 bot walls)."""
    s = session or requests.Session()
    keep = []
    for src in sources:
        url = src["url"]
        if "vertexaisearch.cloud.google.com" in url:  # grounding redirect links expire; not useful in a description
            continue
        try:
            r = s.get(url, timeout=timeout, allow_redirects=True, stream=True,
                      headers={"User-Agent": "Mozilla/5.0 (offgrid-autopilot link check)"})
            code = r.status_code; r.close()
        except Exception:  # noqa
            code = None
        if code in (404, 410):
            log.warning("dropping dead source %s (%s)", url, code); continue
        keep.append(dict(src, checked=code))
    return keep


def research(gem, topic, cfg):
    g = cfg["gemini"]
    prompt = RESEARCH_PROMPT.format(title=topic["title"], angle=topic.get("angle", ""))
    if g.get("try_search_grounding", True):
        try:
            text, model, meta = gem.generate(prompt, g["research_models"], search=True, max_tokens=3000)
            return dict(notes=text, grounded=bool(meta.get("groundingChunks")), model=model)
        except GeminiError as e:
            log.warning("grounded research unavailable (%s); asking without search", str(e)[:160])
    text, model, _ = gem.generate(prompt, g["research_models"] + g["script_models"], max_tokens=3000)
    return dict(notes=text, grounded=False, model=model)


def write_script(gem, topic, notes, cfg):
    g = cfg["gemini"]
    prompt = SCRIPT_PROMPT.format(title=topic["title"], angle=topic.get("angle", ""), notes=notes.get("notes", ""), **_opts(cfg))
    text, model, _ = gem.generate(prompt, g["script_models"], json_mode=True, system=SYSTEM, max_tokens=8192)
    try:
        raw = parse_json(text)
    except ValueError:
        raw = {}
    script, probs = validate(raw, cfg)
    if probs:
        log.warning("short script problems, one repair: %s", probs)
        fix = prompt + "\n=== YOUR PREVIOUS ANSWER ===\n" + json.dumps(raw, ensure_ascii=False)[:20000] + \
            "\n=== FIX THESE PROBLEMS ===\n- " + "\n- ".join(probs) + "\nReturn the full corrected JSON only."
        text, model, _ = gem.generate(fix, g["script_models"], json_mode=True, system=SYSTEM, max_tokens=8192)
        script2, probs2 = validate(parse_json(text), cfg)
        if len(probs2) <= len(probs):
            script, probs, raw = script2, probs2, parse_json(text)
    if any("too short" in p or "too long" in p or "few beats" in p or "no sources" in p for p in probs):
        raise RuntimeError("short script failed validation: " + "; ".join(probs))
    script["model"] = model
    return script


def fact_check(gem, script, notes, cfg):
    """One extra call; returns (script, changes). On any failure the unchecked script is kept (and logged)."""
    g = cfg["gemini"]
    slim = {k: script[k] for k in ("title", "hook", "character", "palette", "summary", "tags", "pinned_comment", "sources", "beats")}
    try:
        text, model, _ = gem.generate(FACTCHECK_PROMPT.format(notes=notes.get("notes", ""), script=json.dumps(slim, ensure_ascii=False)),
                                      g["script_models"], json_mode=True, system=SYSTEM, max_tokens=8192)
        res = parse_json(text)
        fixed, probs = validate(res.get("script") or {}, cfg)
        hard = [p for p in probs if "too short" in p or "too long" in p or "few beats" in p or "no sources" in p]
        if hard or len(fixed["beats"]) < len(script["beats"]) - 2:
            log.warning("fact-check reply unusable (%s); keeping the original script", hard or "beats dropped")
            return script, ["fact-check reply unusable; original kept"]
        fixed["seed"] = script["seed"]; fixed["model"] = script.get("model")
        changes = [str(c)[:200] for c in res.get("changes") or []]
        log.info("fact-check (%s): %s", res.get("verdict"), changes[:6])
        return fixed, changes
    except Exception as e:  # noqa
        log.warning("fact-check failed (%s); keeping the original script", str(e)[:200])
        return script, [f"fact-check skipped: {str(e)[:120]}"]


def new_ideas(gem, existing_titles, cfg, n=10):
    text, model, _ = gem.generate(IDEAS_PROMPT.format(n=n, existing="; ".join(existing_titles)[:6000]),
                                  cfg["gemini"]["script_models"], json_mode=True, max_tokens=4000)
    ideas = parse_json(text).get("ideas", [])
    out = []
    for it in ideas:
        t = str(it.get("title", "")).strip()
        if t:
            out.append(dict(title=t, angle=str(it.get("angle", "")).strip(), sources=[s for s in it.get("sources", []) if isinstance(s, dict) and s.get("url")]))
    return out
