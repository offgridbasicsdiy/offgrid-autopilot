"""Step 1: research notes for an episode (prices, specs, safety facts), ideally grounded in Google Search.

One Gemini call. If the free tier refuses Search grounding, the same question is asked without it
and the notes are marked UNVERIFIED so the script words every price as "about $X, check current prices".
"""
import datetime

from .config import log
from .gemini import GeminiError

PROMPT = """You are the researcher for "Off-Grid Basics", a friendly faceless YouTube channel about self-sufficiency
for beginners in {region}. Every video shows 3 ways to reach the same goal.

Episode: Series {series_number} "{series_name}", episode {episode}: "{title_hint}"
Brief: {brief}

Today is {today}. Write compact research notes (plain text, max ~700 words) for the scriptwriter:
1. For each of the 3 ways: what it is, typical US cost (a range and a sensible "about $X" figure), time needed,
   tools and parts list (each item with a typical price if relevant), skill level, real-world pros and cons.
2. Key numbers and rules of thumb the video needs (with the formula if there is math), and one worked example.
3. Safety rules that genuinely apply (electrical: fuse batteries, wire gauge, never backfeed, electrician;
   digging: call 811; structures: permits, wind, ladders; water: food-grade; fuel: carbon monoxide; etc.).
4. Sources: list the web pages (title + URL) you relied on.
Never invent precise prices: if unsure, give a rounded range. Be factual and concise."""


def research(gem, topic, cfg):
    g = cfg["gemini"]
    args = dict(region=cfg["channel"].get("home_region", "the US"), today=datetime.date.today().isoformat(), **{
        k: topic.get(k, "") for k in ("series_number", "series_name", "episode", "title_hint", "brief")})
    prompt = PROMPT.format(**args)
    if g.get("try_search_grounding", True):
        try:
            text, model, meta = gem.generate(prompt, g["research_models"], search=True, max_tokens=4096)
            if meta.get("webSearchQueries") or meta.get("groundingChunks"):
                srcs = [dict(title=c.get("web", {}).get("title", ""), url=c.get("web", {}).get("uri", ""))
                        for c in meta.get("groundingChunks", []) if c.get("web")]
                log.info("research grounded with Google Search via %s (%d sources)", model, len(srcs))
                return dict(notes=text, grounded=True, model=model, sources=srcs)
            log.info("research reply from %s was not grounded; treating prices as unverified", model)
            return dict(notes=text, grounded=False, model=model, sources=[])
        except GeminiError as e:
            log.warning("search grounding unavailable (%s); falling back to ungrounded research", str(e)[:160])
    text, model, _ = gem.generate(prompt, g["research_models"] + g["script_models"], max_tokens=4096)
    return dict(notes=text, grounded=False, model=model, sources=[])
