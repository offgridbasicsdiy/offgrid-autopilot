"""Episode queue (topics.yaml) and the published log (published.json)."""
import datetime
import json

import yaml

from .config import PUBLISHED_PATH, TOPICS_PATH, load_json, log, save_json
from .gemini import parse_json

HEADER = """# Episode queue. The app takes the FIRST item, makes the video, posts it, and removes it from this list.
# Add, remove or reorder items here any time (pencil icon on GitHub). When the list is empty the app
# plans a brand-new 5-episode series on its own and appends it.
"""


def load_topics(path=TOPICS_PATH):
    with open(path) as f:
        return yaml.safe_load(f) or {}


def save_topics(data, path=TOPICS_PATH):
    with open(path, "w") as f:
        f.write(HEADER)
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, width=110)


def load_published(path=PUBLISHED_PATH):
    return load_json(path, {"playlists": {}, "videos": []})


def previous_episode(pub, topic):
    """Most relevant earlier video: same series previous episode, else the newest video."""
    vids = pub.get("videos", [])
    same = [v for v in vids if v.get("series_number") == topic.get("series_number") and v.get("episode", 0) < topic.get("episode", 0)]
    if same:
        return max(same, key=lambda v: v["episode"])
    return vids[-1] if vids else None


def covered_series(pub, cfg, topics):
    names = list(cfg.get("series", {}).get("covered_topics", []))
    names += sorted({f'Series {v["series_number"]}: {v["series_name"]}' for v in pub.get("videos", [])})
    names += sorted({f'Series {q["series_number"]}: {q["series_name"]}' for q in topics.get("queue", [])})
    return names


PLAN_PROMPT = """You plan series for "Off-Grid Basics", a beginner-friendly faceless YouTube channel about self-sufficiency
(viewers mostly in {region}). Each episode shows 3 ways to reach the same goal (cost, time, tools, pros/cons, which to pick, safety).
Already covered or planned (do NOT repeat or overlap): {covered}.
Plan the next {n}-episode series on ONE new self-sufficiency topic that beginners search for (ideas: heating with wood, food
storage and canning, backyard chickens, gardening and season extension, well water and pumps, composting toilets and septic,
home security and outage prep, DIY tool/fabrication basics, cooking without power). Episode 1 is an overview "3 ways" video;
episodes 2-5 go deeper; the last one is a finale. Make titles concrete and clickable but honest.
Answer JSON only: {{"series_name": "...", "playlist_title": "...", "episodes": [{{"episode": 1, "title_hint": "...",
"brief": "3-5 sentences: the 3 ways, key numbers, tools, safety rules", "next_hint": "short title of the following episode"}}, ...]}}"""


def plan_next_series(gem, cfg, topics, pub):
    n = cfg.get("series", {}).get("episodes_per_series", 5)
    nums = [v.get("series_number", 0) for v in pub.get("videos", [])] + [q.get("series_number", 0) for q in topics.get("queue", [])]
    nums.append((topics.get("current_series") or {}).get("number", 0))
    number = max(nums + [0]) + 1
    prompt = PLAN_PROMPT.format(region=cfg["channel"].get("home_region", "the US"), covered="; ".join(covered_series(pub, cfg, topics)), n=n)
    text, model, _ = gem.generate(prompt, cfg["gemini"]["script_models"], json_mode=True, max_tokens=6000)
    plan = parse_json(text)
    eps = plan.get("episodes", [])[:n]
    if len(eps) < 3:
        raise RuntimeError(f"series plan too short: {json.dumps(plan)[:300]}")
    name = str(plan.get("series_name", f"Series {number}")).strip()
    for i, e in enumerate(eps):
        topics.setdefault("queue", []).append(dict(series_number=number, series_name=name, episode=i + 1,
                                                   title_hint=str(e.get("title_hint", "")), brief=str(e.get("brief", "")),
                                                   next_hint=str(e.get("next_hint", "")) if i < len(eps) - 1 else "a brand-new series",
                                                   playlist_title=str(plan.get("playlist_title") or name)))
    log.info("planned new series %d '%s' with %d episodes (model %s)", number, name, len(eps), model)
    return topics


def next_topic(topics):
    q = topics.get("queue") or []
    return q[0] if q else None


def mark_published(topics, pub, topic, result):
    """Remove topic from the queue and add the video to the published log."""
    q = topics.get("queue") or []
    if q and q[0].get("series_number") == topic.get("series_number") and q[0].get("episode") == topic.get("episode"):
        q.pop(0)
    topics["current_series"] = dict(number=topic["series_number"], name=topic["series_name"],
                                    playlist_title=topic.get("playlist_title") or topic["series_name"])
    pub.setdefault("videos", []).append(dict(
        series_number=topic["series_number"], series_name=topic["series_name"], episode=topic["episode"],
        title=result["title"], video_id=result["video_id"], url=f"https://youtu.be/{result['video_id']}",
        published=datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), privacy=result.get("privacy"),
        publish_at=result.get("publish_at"), playlist_id=result.get("playlist_id"), by="autopilot"))
    if result.get("playlist_id"):
        pub.setdefault("playlists", {})[topic.get("playlist_title") or topic["series_name"]] = result["playlist_id"]
    save_json(PUBLISHED_PATH, pub)
    save_topics(topics)
