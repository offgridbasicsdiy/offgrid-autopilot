"""The episode script format: the fixed set of animation templates the renderer knows, and validation.

Gemini must answer with JSON in exactly this shape. Anything it gets wrong is repaired here where
possible (text trimmed, unknown icons swapped, missing cues spread evenly) and reported as a
"problem" where not (missing comparison card, too short...). Hard problems trigger one repair call.
"""
import copy
import re

ICONS = ["sun", "panel", "battery", "plug", "bolt", "fuse", "wire", "inverter", "controller", "meter", "bulb",
         "fridge", "house", "drop", "barrel", "filter", "pipe", "faucet", "snow", "thermometer", "flame", "wrench",
         "drill", "saw", "hammer", "tape", "level", "shovel", "pencil", "calculator", "bill", "calendar", "clock",
         "dollar", "check", "warning", "shield", "seedling", "egg", "jar", "log", "bucket", "gear", "cloud", "wind",
         "phone", "box", "weld", "bolt_nut", "leaf"]

FLOW_KINDS = ["power", "water", "heat", "air", "money", "generic"]

# template -> (what it is for, example params). The example doubles as documentation in the prompt.
TEMPLATES = {
    "title_card": ("Opening hook over a stock photo. Use ONCE, first scene.",
                   {"title": "How Much Solar Do You Need?", "subtitle": "3 ways to size it", "photo_query": "solar panels farmhouse roof"}),
    "three_ways_map": ("Map of the 3 ways branching from the goal. Use once, right after the intro.",
                       {"goal": "Size your solar", "ways": [
                           {"name": "Appliance labels", "cost": "free", "photo_query": "appliance energy label", "cue": "read the labels"},
                           {"name": "Plug-in watt meter", "cost": "about $25", "photo_query": "plug in power meter", "cue": "watt meter"},
                           {"name": "Your electric bill", "cost": "free", "photo_query": "electric bill paper", "cue": "electric bill"}]}),
    "chapter_card": ("Starts each way (WAY 1/2/3), and optionally Safety/Comparison chapters.",
                     {"label": "WAY 1", "title": "Read the appliance labels", "stats": ["Free", "About 30 min", "Tools: pencil, paper"],
                      "photo_query": "refrigerator label watts"}),
    "parts_grid": ("Photos of the tools/parts, each popping in when the narration names it (use for EVERY way).",
                   {"title": "WAY 2: WHAT YOU NEED", "items": [
                       {"label": "Plug-in watt meter (about $25)", "photo_query": "electricity usage monitor plug", "cue": "a plug-in watt meter"},
                       {"label": "Notebook", "photo_query": "notebook pencil", "cue": "a notebook"}], "foot": "No tools needed"}),
    "step_sequence": ("ANIMATED how-to steps (each step card pops, active step animates). Use for every process.",
                      {"title": "Measure with a watt meter", "steps": [
                          {"title": "Plug in the meter", "detail": "Meter into the wall, fridge into the meter", "icon": "plug", "cue": "plug the meter"},
                          {"title": "Wait 3 days", "detail": "Catches the compressor cycling on and off", "icon": "calendar", "cue": "wait three days"},
                          {"title": "Read the kWh", "detail": "Divide by days for a daily number", "icon": "meter", "cue": "read the total"}]}),
    "flow_diagram": ("ANIMATED flow of power/water/heat/air/money through parts, nodes appear as named.",
                     {"title": "Where the power goes", "kind": "power", "nodes": [
                         {"label": "Sun", "icon": "sun", "note": "", "cue": "the sun"},
                         {"label": "Panel", "icon": "panel", "note": "100 W", "cue": "the panel"},
                         {"label": "Battery", "icon": "battery", "note": "1,280 Wh", "cue": "the battery"},
                         {"label": "Fridge", "icon": "fridge", "note": "", "cue": "your fridge"}]}),
    "bar_compare": ("ANIMATED bars growing to compare numbers (cost, watt-hours, hours...).",
                    {"title": "Daily use, watt-hours", "unit": "Wh", "bars": [
                        {"label": "Fridge", "value": 1300, "display": "1,300 Wh", "cue": "the fridge"},
                        {"label": "Lights", "value": 180, "display": "180 Wh", "cue": "lights"}], "highlight": 0, "note": "Estimates"}),
    "calculation": ("ANIMATED worked math: lines appear, result counts up.",
                    {"title": "Panel size", "lines": [{"text": "1,800 Wh per day", "cue": "eighteen hundred"},
                                                      {"text": "÷ 4 sun hours ÷ 0.75", "cue": "divide by four"}],
                     "result": {"label": "Panel watts", "value": 600, "prefix": "", "unit": "W", "cue": "about six hundred"}}),
    "cut_list": ("ANIMATED cut list on a stock length (steel tube, lumber, pipe) with dimension lines.",
                 {"title": "Cut list: 1x1 steel tube", "material": "1 in square steel tube, 16 ga", "stock_length": 240, "unit": "in",
                  "pieces": [{"label": "Legs", "length": 36, "qty": 2, "cue": "two legs"},
                             {"label": "Rails", "length": 66, "qty": 2, "cue": "two rails"}], "note": "Add 1/8 in per cut for the blade"}),
    "frame_diagram": ("ANIMATED dimensioned drawing: rect (panel/board), tilt (triangle tilt frame with angle), box (container).",
                      {"title": "Tilt frame side view", "shape": "tilt", "width": 60, "height": 34, "depth": None, "angle": 42, "unit": "in",
                       "labels": [{"text": "Back leg 34 in", "cue": "back leg"}, {"text": "Tilt about 42°", "cue": "forty-two degrees"}]}),
    "timeline": ("ANIMATED timeline of events or a schedule.",
                 {"title": "A winter outage, hour by hour", "events": [{"when": "0 h", "label": "Power out", "cue": "power goes out"},
                                                                       {"when": "4 h", "label": "Fridge check", "cue": "four hours"}]}),
    "checklist": ("ANIMATED checklist; style safety for the safety chapter (REQUIRED once).",
                  {"title": "Safety first", "style": "safety", "items": [
                      {"text": "Fuse every battery at the + terminal", "kind": "do", "cue": "fuse every battery"},
                      {"text": "Never backfeed a house outlet", "kind": "dont", "cue": "never backfeed"}]}),
    "pros_cons": ("Good / not-so-good card for one way (one per way).",
                  {"title": "WAY 1: APPLIANCE LABELS", "pros": ["Free", "Quick"], "cons": ["Labels show maximums", "Misses surges"],
                   "photo_query": "appliance label"}),
    "comparison_table": ("The 3 ways side by side (REQUIRED once, near the end).",
                         {"columns": ["Way", "Cost", "Time", "Accuracy", "Best for"], "rows": [
                             {"name": "Labels", "values": ["Free", "30 min", "Rough", "Quick estimate"]},
                             {"name": "Watt meter", "values": ["~$25", "3 days", "Best", "Real numbers"]},
                             {"name": "Electric bill", "values": ["Free", "10 min", "Whole house", "Big picture"]}], "note": "Prices vary"}),
    "which_to_pick": ("Which way to pick (REQUIRED once, after the comparison).",
                      {"rows": [{"if": "You want a quick estimate", "pick": "Way 1: labels"},
                                {"if": "You want real numbers", "pick": "Way 2: watt meter"},
                                {"if": "You're sizing the whole house", "pick": "Way 3: the bill"}], "footer": "Size up 25% for winter"}),
    "end_card": ("Final scene: subscribe + next episode.", {"next_title": "Batteries compared", "question": "Which way would you use?"}),
    "photo": ("A stock photo with a caption. Max ONE per video and NEVER for a step or process.",
              {"photo_query": "snow covered solar panels", "caption": "Winter sun is weaker"}),
}

ANIMATED = {"three_ways_map", "step_sequence", "flow_diagram", "bar_compare", "calculation", "cut_list", "frame_diagram",
            "timeline", "checklist"}

LIMITS = dict(title=46, label=40, small=34, detail=80, stat=30, text=62, cell=22)


def _s(v, n):
    v = "" if v is None else str(v)
    v = re.sub(r"\s+", " ", v).strip()
    if len(v) > n:
        cut = v[:n - 1].rsplit(" ", 1)[0]
        v = (cut if len(cut) > n * 0.6 else v[:n - 1]) + "…"
    return v


def _num(v, d=0.0):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(v)))
    except ValueError:
        return d


def norm_text(s):
    s = s.lower().replace("’", "'")
    return re.sub(r"[^a-z0-9'%$ ]+", " ", s).split()


def find_cue(narration, cue):
    """Character index of cue inside narration (word-normalized match), or -1."""
    if not cue:
        return -1
    words = [(m.group(0), m.start()) for m in re.finditer(r"\S+", narration)]
    nw = [" ".join(norm_text(w)) for w, _ in words]
    cw = norm_text(cue)
    if not cw:
        return -1
    for i in range(len(nw) - len(cw) + 1):
        if all(nw[i + k] == cw[k] for k in range(len(cw))):
            return words[i][1]
    # fallback: first word sequence of 2
    if len(cw) >= 2:
        for i in range(len(nw) - 1):
            if nw[i] == cw[0] and nw[i + 1] == cw[1]:
                return words[i][1]
    return -1


def _items(lst, lo, hi, fn):
    lst = [x for x in (lst or []) if x is not None][:hi]
    return [fn(x) for x in lst]


def clean_scene(sc):
    """Normalize one scene in place-ish; returns (scene, problems)."""
    probs = []
    tpl = sc.get("template")
    if tpl not in TEMPLATES:
        probs.append(f"unknown template {tpl!r}")
        tpl = "step_sequence" if sc.get("params", {}).get("steps") else "checklist"
    p = copy.deepcopy(sc.get("params") or {})
    L = LIMITS
    icon = lambda v: v if v in ICONS else "gear"
    if tpl == "title_card":
        p = dict(title=_s(p.get("title"), 52), subtitle=_s(p.get("subtitle"), 60), photo_query=_s(p.get("photo_query"), 60))
    elif tpl == "three_ways_map":
        p = dict(goal=_s(p.get("goal"), 30), ways=_items(p.get("ways"), 3, 3, lambda w: dict(
            name=_s(w.get("name"), L["small"]), cost=_s(w.get("cost"), 18), photo_query=_s(w.get("photo_query"), 60), cue=w.get("cue", ""))))
        if len(p["ways"]) != 3:
            probs.append("three_ways_map needs exactly 3 ways")
    elif tpl == "chapter_card":
        p = dict(label=_s(p.get("label"), 16), title=_s(p.get("title"), 34), stats=[_s(x, L["stat"]) for x in (p.get("stats") or [])[:3]],
                 photo_query=_s(p.get("photo_query"), 60))
    elif tpl == "parts_grid":
        p = dict(title=_s(p.get("title"), 40), foot=_s(p.get("foot"), 60) or None, items=_items(p.get("items"), 2, 8, lambda it: dict(
            label=_s(it.get("label"), L["label"]), photo_query=_s(it.get("photo_query") or it.get("label"), 60), cue=it.get("cue", ""))))
        if len(p["items"]) < 2:
            probs.append("parts_grid needs at least 2 items")
    elif tpl == "step_sequence":
        p = dict(title=_s(p.get("title"), 40), steps=_items(p.get("steps"), 2, 6, lambda st: dict(
            title=_s(st.get("title"), 28), detail=_s(st.get("detail"), L["detail"]), icon=icon(st.get("icon")), cue=st.get("cue", ""))))
        if len(p["steps"]) < 2:
            probs.append("step_sequence needs at least 2 steps")
    elif tpl == "flow_diagram":
        k = p.get("kind") if p.get("kind") in FLOW_KINDS else "generic"
        p = dict(title=_s(p.get("title"), 40), kind=k, nodes=_items(p.get("nodes"), 2, 6, lambda n: dict(
            label=_s(n.get("label"), 18), icon=icon(n.get("icon")), note=_s(n.get("note"), 18), cue=n.get("cue", ""))))
        if len(p["nodes"]) < 2:
            probs.append("flow_diagram needs at least 2 nodes")
    elif tpl == "bar_compare":
        bars = _items(p.get("bars"), 2, 6, lambda b: dict(label=_s(b.get("label"), 24), value=max(_num(b.get("value")), 0.0),
                                                          display=_s(b.get("display") or b.get("value"), 18), cue=b.get("cue", "")))
        hl = p.get("highlight")
        p = dict(title=_s(p.get("title"), 40), unit=_s(p.get("unit"), 10), bars=bars, note=_s(p.get("note"), 70),
                 highlight=int(hl) if isinstance(hl, (int, float)) and 0 <= int(hl) < len(bars) else None)
        if len(bars) < 2 or max([b["value"] for b in bars] or [0]) <= 0:
            probs.append("bar_compare needs 2+ bars with positive values")
    elif tpl == "calculation":
        r = p.get("result") or {}
        p = dict(title=_s(p.get("title"), 40), lines=_items(p.get("lines"), 1, 4, lambda ln: dict(text=_s(ln.get("text"), 40), cue=ln.get("cue", ""))),
                 result=dict(label=_s(r.get("label"), 28), value=_num(r.get("value")), prefix=_s(r.get("prefix"), 3), unit=_s(r.get("unit"), 12), cue=r.get("cue", "")))
    elif tpl == "cut_list":
        unit = p.get("unit") if p.get("unit") in ("in", "ft", "cm", "mm") else "in"
        p = dict(title=_s(p.get("title"), 40), material=_s(p.get("material"), 50), unit=unit, note=_s(p.get("note"), 70),
                 stock_length=max(_num(p.get("stock_length"), 0), 1.0), pieces=_items(p.get("pieces"), 1, 6, lambda pc: dict(
                     label=_s(pc.get("label"), 18), length=max(_num(pc.get("length"), 1), 0.1), qty=max(int(_num(pc.get("qty"), 1)), 1), cue=pc.get("cue", ""))))
        need = sum(pc["length"] * pc["qty"] for pc in p["pieces"])
        if need > p["stock_length"]:
            p["stock_length"] = need * 1.1  # keep drawing sane; total stock shown as needed
    elif tpl == "frame_diagram":
        shape = p.get("shape") if p.get("shape") in ("rect", "tilt", "box") else "rect"
        p = dict(title=_s(p.get("title"), 40), shape=shape, unit=_s(p.get("unit") or "in", 4), width=max(_num(p.get("width"), 10), 0.1),
                 height=max(_num(p.get("height"), 10), 0.1), depth=_num(p.get("depth"), 0) or None, angle=_num(p.get("angle"), 0) or None,
                 labels=_items(p.get("labels"), 0, 4, lambda lb: dict(text=_s(lb.get("text"), 34), cue=lb.get("cue", ""))))
    elif tpl == "timeline":
        p = dict(title=_s(p.get("title"), 40), events=_items(p.get("events"), 2, 6, lambda e: dict(
            when=_s(e.get("when"), 12), label=_s(e.get("label"), 26), cue=e.get("cue", ""))))
    elif tpl == "checklist":
        p = dict(title=_s(p.get("title"), 40), style="safety" if p.get("style") == "safety" else "normal",
                 items=_items(p.get("items"), 2, 6, lambda it: dict(text=_s(it.get("text"), L["text"]),
                                                                    kind=it.get("kind") if it.get("kind") in ("do", "dont", "warn") else "do", cue=it.get("cue", ""))))
    elif tpl == "pros_cons":
        p = dict(title=_s(p.get("title"), 40), pros=[_s(x, 34) for x in (p.get("pros") or [])[:4]], cons=[_s(x, 34) for x in (p.get("cons") or [])[:4]],
                 photo_query=_s(p.get("photo_query"), 60))
    elif tpl == "comparison_table":
        cols = [_s(c, 14) for c in (p.get("columns") or [])[:5]]
        rows = _items(p.get("rows"), 3, 3, lambda r: dict(name=_s(r.get("name"), 22), values=[_s(v, L["cell"]) for v in (r.get("values") or [])[:4]]))
        if len(cols) < 3 or len(rows) != 3:
            probs.append("comparison_table needs 3+ columns and exactly 3 rows")
        for r in rows:
            r["values"] = (r["values"] + [""] * 4)[:max(len(cols) - 1, 1)]
        p = dict(columns=cols, rows=rows, note=_s(p.get("note"), 80))
    elif tpl == "which_to_pick":
        p = dict(rows=_items(p.get("rows"), 3, 3, lambda r: dict(**{"if": _s(r.get("if"), 50), "pick": _s(r.get("pick"), 40)})),
                 footer=_s(p.get("footer"), 70))
    elif tpl == "end_card":
        p = dict(next_title=_s(p.get("next_title"), 40), question=_s(p.get("question"), 50))
    elif tpl == "photo":
        p = dict(photo_query=_s(p.get("photo_query"), 60), caption=_s(p.get("caption"), 50))
    narr = re.sub(r"\s+", " ", str(sc.get("narration") or "")).strip()
    if len(narr) < 20:
        probs.append("scene has empty/too-short narration")
    return dict(template=tpl, chapter=_s(sc.get("chapter"), 40) or None, narration=narr, params=p), probs


def validate(script, full=True):
    """Return (clean_script, problems). problems non-empty = needs repair or fails."""
    probs = []
    scenes, cleaned = script.get("scenes") or [], []
    for i, sc in enumerate(scenes):
        c, pr = clean_scene(sc)
        cleaned.append(c)
        probs += [f"scene {i + 1}: {x}" for x in pr]
    tcount = {}
    for c in cleaned:
        tcount[c["template"]] = tcount.get(c["template"], 0) + 1
    words = sum(len(c["narration"].split()) for c in cleaned)
    if full:
        need = {"title_card": 1, "three_ways_map": 1, "chapter_card": 3, "parts_grid": 3, "pros_cons": 3,
                "comparison_table": 1, "which_to_pick": 1, "end_card": 1}
        for k, n in need.items():
            if tcount.get(k, 0) < n:
                probs.append(f"needs at least {n} {k} scene(s), has {tcount.get(k, 0)}")
        if sum(tcount.get(k, 0) for k in ANIMATED) < 6:
            probs.append("needs at least 6 animated process scenes (step_sequence/flow_diagram/calculation/cut_list/...)")
        if not any(c["template"] == "checklist" and c["params"].get("style") == "safety" for c in cleaned):
            probs.append("needs a safety checklist scene (style safety)")
        if tcount.get("photo", 0) > 1:
            probs.append("at most one photo scene")
        if words < 1000:
            probs.append(f"narration too short: {words} words (target 1,250-1,450)")
        if words > 1750:
            probs.append(f"narration too long: {words} words (target 1,250-1,450)")
        if cleaned and cleaned[-1]["template"] != "end_card":
            probs.append("last scene must be end_card")
    if cleaned and not cleaned[0].get("chapter"):
        cleaned[0]["chapter"] = "Intro"
    meta = dict(script)
    meta["scenes"] = cleaned
    meta["title"] = _s(script.get("title"), 95)
    meta["tags"] = [str(t)[:40] for t in (script.get("tags") or [])][:30]
    meta["sources"] = [str(s)[:300] for s in (script.get("sources") or [])][:25]
    meta["thumbnail_text"] = _s(script.get("thumbnail_text") or "WHICH ONE?", 14)
    meta["thumbnail_badges"] = [_s(b, 12) for b in (script.get("thumbnail_badges") or [])][:3]
    meta["word_count"] = words
    return meta, probs


def collect_photo_queries(script):
    """All (query) strings the episode needs photos for, in order, deduplicated."""
    qs = []
    def add(q):
        if q and q not in qs:
            qs.append(q)
    for sc in script["scenes"]:
        p = sc["params"]
        add(p.get("photo_query"))
        for w in p.get("ways", []) or []:
            add(w.get("photo_query"))
        for it in p.get("items", []) if sc["template"] == "parts_grid" else []:
            add(it.get("photo_query"))
    return qs
