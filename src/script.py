"""Step 2: write the episode as structured JSON scenes (narration + animation template + params).

One Gemini call, plus at most one repair call when validation finds structural problems.
"""
import json

from .config import log
from .gemini import parse_json
from .schema import ICONS, FLOW_KINDS, TEMPLATES, validate

SYSTEM = """You write scripts for "Off-Grid Basics" (YouTube @offgridbasicsdiy), a faceless channel: an AI narrator
(friendly, plain-spoken, easy to follow, a little warm humour, never hype) over photos and code-drawn animations.
Audience: beginners who want to be more self-sufficient. You answer ONLY with one JSON object."""

FORMAT = """
=== EPISODE FORMAT (follow exactly) ===
Every video shows 3 WAYS to reach the same goal and is 8-10 minutes: total narration 1,250-1,450 words across 20-28 scenes
(each scene 25-90 words; a scene = one visual). Scene order:
 1. title_card (hook: a relatable problem + promise of 3 ways; welcome to the series/episode)
 2. three_ways_map (name the 3 ways with rough cost)
 3. For EACH way (1, 2, 3): chapter_card (label "WAY n", stats: cost / time / skill or tools)
    -> parts_grid (photos of every tool/part as the narration names them, with rough prices)
    -> 1-3 ANIMATED scenes showing the process step by step (step_sequence, flow_diagram, calculation,
       cut_list, frame_diagram, timeline, bar_compare) -> pros_cons
 4. chapter_card "SAFETY" + checklist with style "safety" (topic-relevant rules)
 5. comparison_table (3 rows = the 3 ways) -> which_to_pick -> end_card (next episode + a question for comments)
Every process, procedure or how-to step MUST be an animated template, never a photo. "photo" may be used at most once.
Put "chapter" (a short YouTube chapter name) on the first scene of each section: Intro, the 3 ways, Safety, Comparison + which to pick, Next episode.

=== WRITING RULES ===
- Narration is read by text-to-speech: no symbols (write "about 25 dollars" or "$25" but never "~", "÷", "/", "°", "&"),
  write units as words ("100 watts", "12 volts", "40 degrees"), no headings, no stage directions, no emojis.
- Short, friendly sentences. Speak as "I" to "you". Say which way you'd pick and why.
- PRICES: use only prices supported by the research notes, rounded ("about $25"). Never invent exact prices like $147.99.
  {price_rule}
- When a parts_grid lists items, the narration of THAT scene names each item in order, and each item's "cue" is copied from it.
- Every "cue" = 2-5 CONSECUTIVE words copied EXACTLY from that same scene's narration, at the moment the element should appear.
- On-screen text is short (titles <= 40 characters, step details <= 80). Symbols are fine on screen.
- Icons must be one of: {icons}. flow_diagram kind one of: {kinds}.
- photo_query: 2-4 plain English words for a stock photo of that exact tool/part/scene (e.g. "cordless drill", "lifepo4 battery").
- Safety: always include the rules that apply (electrical: fuse every battery at the positive terminal, right wire size,
  never backfeed a house outlet, licensed electrician for house wiring; digging: call 811; structures: permits, wind, ladder
  safety; fuel/generators: carbon monoxide; water: food-grade containers). Add a one-line "general info, not professional advice" mention in the safety scene.

=== TEMPLATES (template name: purpose; example params) ===
{templates}

=== OUTPUT JSON ===
{{"title": "<= 70 chars, e.g. 'How Much Solar Do You Need? 3 Ways to Size It'",
  "summary": "2-3 sentence YouTube description opener",
  "ways": [{{"name": "...", "cost": "about $..", "time": "...", "one_line": "..."}}, x3],
  "tags": ["15-20 search tags"], "thumbnail_text": "WHICH ONE? (<= 12 chars)", "thumbnail_badges": ["3 short badges, e.g. FREE", "$25", "FREE"],
  "sources": ["Title - URL", ...], "fb_post": "friendly Facebook post, <= 900 chars, emojis ok, ends with 'Full video on YouTube: @offgridbasicsdiy'",
  "pinned_comment": "question for viewers", "next_episode": "...",
  "scenes": [{{"chapter": "Intro" or null, "template": "title_card", "narration": "...", "params": {{...}}}}, ...]}}
"""


def _templates_doc():
    return "\n".join(f"- {k}: {d}\n  {json.dumps(ex, ensure_ascii=False)}" for k, (d, ex) in TEMPLATES.items())


def build_prompt(topic, research, prev_ep, cfg):
    price_rule = ("The notes were checked with live web search; still round them and say prices vary." if research.get("grounded") else
                  "The notes are NOT live-checked: say every price as 'about $X' and add 'check current prices' once in the video.")
    fmt = FORMAT.format(price_rule=price_rule, icons=", ".join(ICONS), kinds=", ".join(FLOW_KINDS), templates=_templates_doc())
    prev = f'Previous episode: "{prev_ep["title"]}" ({prev_ep["url"]}). You may mention it in one short line.' if prev_ep else ""
    return f"""Write episode {topic['episode']} of Series {topic['series_number']} "{topic['series_name']}".
Working title: {topic.get('title_hint', '')}
Brief: {topic.get('brief', '')}
Next episode (for the end card): {topic.get('next_hint', 'the next episode')}
{prev}
Viewers' region: {cfg['channel'].get('home_region', 'the US')} (cold winters; mention cold-weather notes where relevant).
{fmt}
=== RESEARCH NOTES ===
{research.get('notes', '')}
"""


def write_script(gem, topic, research, prev_ep, cfg):
    g = cfg["gemini"]
    prompt = build_prompt(topic, research, prev_ep, cfg)
    text, model, _ = gem.generate(prompt, g["script_models"], json_mode=True, system=SYSTEM, max_tokens=32768)
    log.info("script drafted by %s", model)
    try:
        raw = parse_json(text)
    except ValueError as e:
        raw = {"scenes": []}
        log.warning("script JSON unparsable: %s", e)
    script, probs = validate(raw)
    if probs:
        log.warning("script problems, asking for one repair: %s", probs[:8])
        fix = (prompt + "\n=== YOUR PREVIOUS ANSWER ===\n" + json.dumps(raw, ensure_ascii=False)[:60000] +
               "\n=== PROBLEMS TO FIX ===\n- " + "\n- ".join(probs) + "\nReturn the full corrected JSON object only.")
        text, model, _ = gem.generate(fix, g["script_models"], json_mode=True, system=SYSTEM, max_tokens=32768)
        raw2 = parse_json(text)
        script2, probs2 = validate(raw2)
        if len(probs2) < len(probs) or not probs2:
            script, probs = script2, probs2
    hard = [p for p in probs if "needs" in p or "too short" in p or "too long" in p or "end_card" in p]
    if hard:
        raise RuntimeError("script failed validation after repair: " + "; ".join(hard))
    script["research_grounded"] = bool(research.get("grounded"))
    script["model"] = model
    return script
