"""The Shorts idea queue (shorts_topics.yaml) and the Shorts part of the published log (published.json -> "shorts")."""
import datetime
import re

import yaml

from ..config import ROOT, log, save_json, PUBLISHED_PATH
import os

SHORTS_TOPICS_PATH = os.path.join(ROOT, "shorts_topics.yaml")

HEADER = """# "What If…" Shorts queue. The app takes the FIRST item on each Short day (Tue/Thu/Sat/Sun), posts it and removes it.
# Edit freely (pencil icon on GitHub): add, remove or reorder ideas. "angle" guides the story; "sources" are added to the
# description (the app also adds the sources its research finds). When fewer than `low_water` ideas are left, Gemini
# suggests new ones that don't repeat anything already posted or queued.
"""

STOP = set("what if would happen the a an of to in on and for earth's earth".split())


def load(path=SHORTS_TOPICS_PATH):
    if not os.path.exists(path):
        return {"queue": []}
    with open(path) as f:
        return yaml.safe_load(f) or {"queue": []}


def save(data, path=SHORTS_TOPICS_PATH):
    with open(path, "w") as f:
        f.write(HEADER)
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, width=110)


def _words(t):
    return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in STOP and len(w) > 2}


def similar(a, b):
    A, B = _words(a), _words(b)
    if not A or not B:
        return 0.0
    return len(A & B) / min(len(A), len(B))


def is_duplicate(title, existing, threshold=0.6):
    return any(similar(title, e) >= threshold for e in existing)


def existing_titles(q, pub):
    return [t["title"] for t in q.get("queue", [])] + [v.get("topic") or v.get("title", "") for v in pub.get("shorts", [])]


def refill(q, pub, cfg, gem):
    """Ask Gemini for new ideas when the queue is low. Returns number added (0 when not needed or on failure)."""
    sh = cfg["shorts"]
    if len(q.get("queue", [])) >= sh.get("low_water", 5):
        return 0
    from .script import new_ideas
    try:
        ideas = new_ideas(gem, existing_titles(q, pub), cfg, n=sh.get("ideas_per_refill", 10))
    except Exception as e:  # noqa
        log.warning("could not get new Shorts ideas (%s); continuing with the queue", str(e)[:200])
        return 0
    added = 0
    for it in ideas:
        if is_duplicate(it["title"], existing_titles(q, pub)):
            log.info("skipping duplicate idea: %s", it["title"]); continue
        q.setdefault("queue", []).append(dict(title=it["title"], angle=it["angle"], sources=it["sources"][:4], added_by="gemini",
                                              added=datetime.date.today().isoformat()))
        added += 1
    log.info("added %d new Shorts ideas", added)
    return added


def next_topic(q):
    items = q.get("queue") or []
    return items[0] if items else None


def mark_published(q, pub, topic, result, path=SHORTS_TOPICS_PATH):
    items = q.get("queue") or []
    if items and items[0].get("title") == topic.get("title"):
        items.pop(0)
    pub.setdefault("shorts", []).append(dict(
        topic=topic["title"], title=result["title"], video_id=result["video_id"], url=f"https://youtube.com/shorts/{result['video_id']}",
        published=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), privacy=result.get("privacy"),
        publish_at=result.get("publish_at"), playlist_id=result.get("playlist_id"), images=result.get("images"), by="autopilot"))
    if result.get("playlist_id"):
        pub.setdefault("playlists", {})[result.get("playlist_title", "What If…")] = result["playlist_id"]
    save_json(PUBLISHED_PATH, pub)
    save(q, path)
