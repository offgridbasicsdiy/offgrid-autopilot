"""Title, description (chapters, sources, photo credits, AI disclosure), tags and the Facebook post text."""
from .timeline import chapters, ts


def build_metadata(script, tl, photos, topic, prev_ep, playlist_url=None, voice_engine="edge-tts", cfg=None):
    cfg = cfg or {}
    ways = script.get("ways") or []
    lines = [script.get("summary", "").strip(), ""]
    if ways:
        lines.append("🔧 The 3 ways")
        for i, w in enumerate(ways, 1):
            bits = [b for b in (w.get("cost"), w.get("time")) if b]
            lines.append(f"{i}. {w.get('name', '')}" + (f" ({', '.join(bits)})" if bits else "") + (f": {w['one_line']}" if w.get("one_line") else ""))
        lines.append("")
    if not script.get("research_grounded", False):
        lines += ["💲 Prices are rough estimates; check current prices before you buy.", ""]
    ch = chapters(script, tl)
    if len(ch) >= 3:
        lines.append("⏱ Chapters")
        lines += [f"{ts(t, False)} {name}" for t, name in ch]
        lines.append("")
    if prev_ep:
        lines.append(f"⏮ Previous episode: {prev_ep['title']} → {prev_ep['url']}")
    if script.get("next_episode"):
        lines.append(f"⏭ Next episode: {script['next_episode']}. Subscribe so you don't miss it.")
    if playlist_url:
        lines.append(f"📺 Whole series: {playlist_url}")
    lines.append("")
    srcs = [s for s in script.get("sources", []) if s]
    if srcs:
        lines.append("📚 Sources")
        lines += [f"• {s}" for s in srcs[:15]]
        lines.append("")
    used = [v for v in photos.values() if v]
    if used:
        lines.append("📷 Photo credits")
        seen = set()
        for v in used:
            if v["credit"] in seen:
                continue
            seen.add(v["credit"])
            lines.append(f"• {v['credit']}" + (f" ({v['page']})" if v.get("page") else ""))
        lines.append("")
    lines += [f"🤖 Made with an AI voice ({voice_engine.split(' ')[0]}), AI-assisted research and script, free stock photos and code-drawn animations.",
              "⚠️ General information only, not professional, electrical or structural advice. Follow product manuals and local codes; "
              "use a licensed pro for anything tied into house wiring.", "",
              "#offgrid #selfsufficiency #homestead"]
    desc = "\n".join(lines)
    desc = desc.replace("<", "‹").replace(">", "›")  # YouTube rejects angle brackets
    while len(desc.encode("utf-8")) > 4900:  # YouTube's limit is 5,000 bytes
        desc = desc[:-200].rstrip() + "…"
    tags, total = [], 0
    for t in script.get("tags", []) + ["off grid basics", topic.get("series_name", "")]:
        t = t.replace("<", "").replace(">", "").strip()
        if t and t.lower() not in [x.lower() for x in tags] and total + len(t) + 3 <= 480:
            tags.append(t); total += len(t) + 3
    title = script["title"].replace("<", "").replace(">", "")[:100]
    fb = script.get("fb_post", "").strip()
    if "@offgridbasicsdiy" not in fb:
        fb += "\n\nFull video on YouTube: @offgridbasicsdiy"
    return dict(title=title, description=desc, tags=tags, fb_post=fb, pinned_comment=script.get("pinned_comment", ""),
                chapters=[(round(t, 1), n) for t, n in ch])
