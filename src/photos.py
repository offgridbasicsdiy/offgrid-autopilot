"""Step 4: free stock photos for tools/parts/scenes. Pexels (free key) -> Wikimedia Commons -> Openverse (no keys).
Every photo's credit is recorded and printed in the YouTube description. No AI image generation."""
import io
import json
import os
import re
import time

import requests
from PIL import Image

from .config import log, slugify

UA = "OffGridBasicsAutopilot/1.0 (https://www.youtube.com/@offgridbasicsdiy; free educational channel)"
OK_LICENSES = ("cc0", "cc-zero", "public domain", "pd", "cc by", "cc-by", "cc by-sa", "cc-by-sa", "attribution")


def _pexels(q, s):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return []
    r = s.get("https://api.pexels.com/v1/search", params={"query": q, "per_page": 6, "orientation": "landscape"},
              headers={"Authorization": key}, timeout=30)
    r.raise_for_status()
    return [dict(url=p["src"].get("large2x") or p["src"]["large"], credit=f'Photo by {p.get("photographer", "unknown")} on Pexels',
                 page=p.get("url", ""), license="Pexels License", text=(p.get("alt") or "") + " " + p.get("url", "").replace("-", " "))
            for p in r.json().get("photos", [])]


def _wikimedia(q, s):
    words = q.split()
    out = []
    for k in range(0, max(1, len(words) - 1)):  # relax: drop leading words until something is found
        out = _wikimedia_q(" ".join(words[k:]), s)
        if len(out) >= 2:
            break
    return out


def _wikimedia_q(q, s):
    r = s.get("https://commons.wikimedia.org/w/api.php", params=dict(
        action="query", format="json", generator="search", gsrsearch=f"filetype:bitmap {q}", gsrnamespace=6, gsrlimit=8,
        prop="imageinfo", iiprop="url|extmetadata|size", iiurlwidth=1600), headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    pages = sorted((r.json().get("query", {}).get("pages", {}) or {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata", {})
        lic = re.sub("<[^>]+>", "", md.get("LicenseShortName", {}).get("value", "")).strip()
        if not lic or not any(k in lic.lower() for k in OK_LICENSES) or "nc" in lic.lower().split("-"):
            continue
        if ii.get("width", 0) < 600:
            continue
        artist = re.sub("<[^>]+>", "", md.get("Artist", {}).get("value", "unknown")).strip()[:80]
        out.append(dict(url=ii.get("thumburl") or ii.get("url"), credit=f'{p["title"].replace("File:", "")} by {artist}, {lic}, via Wikimedia Commons',
                        page=ii.get("descriptionurl", ""), license=lic, text=p["title"]))
    return out


def _openverse(q, s):
    r = s.get("https://api.openverse.org/v1/images/", params={"q": q, "page_size": 6, "license_type": "commercial,modification"},
              headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    return [dict(url=x["url"], credit=f'"{x.get("title", "photo")}" by {x.get("creator") or "unknown"}, {x.get("license", "").upper()} {x.get("license_version", "")}, via Openverse',
                 page=x.get("foreign_landing_url", ""), license=x.get("license", ""),
                 text=(x.get("title") or "") + " " + " ".join(t.get("name", "") for t in (x.get("tags") or [])))
            for x in r.json().get("results", [])]


STOP = {"the", "and", "for", "with", "tool", "tools", "kit", "set", "photo", "of", "a", "an", "in", "on", "diy"}


def relevance(q, txt):
    words = [w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 2 and w not in STOP]
    t = txt.lower()
    return sum(1 for w in words if w in t or (w.endswith("s") and w[:-1] in t)), len(words)


PROVIDERS = dict(pexels=_pexels, wikimedia=_wikimedia, openverse=_openverse)


def _download(url, path, s):
    r = s.get(url, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    im = Image.open(io.BytesIO(r.content)).convert("RGB")
    if im.width < 500 or im.height < 350:
        raise ValueError("too small")
    im.thumbnail((2000, 2000))
    im.save(path, quality=90)


def fetch_photos(queries, pdir, order=("pexels", "wikimedia", "openverse"), offline=False):
    """Returns {query: {"path":..., "credit":..., "page":...} or None}. Cached in pdir/photos.json."""
    os.makedirs(pdir, exist_ok=True)
    idx_path = os.path.join(pdir, "photos.json")
    idx = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    s = requests.Session()
    used = {v["page"] for v in idx.values() if v}
    for q in queries:
        if q in idx and (idx[q] is None or os.path.exists(idx[q]["path"])):
            continue
        idx[q] = None
        if offline:
            continue
        for prov in order:
            try:
                cands = PROVIDERS[prov](q, s)
            except Exception as e:  # noqa
                log.info("photo %s: %s failed: %s", q, prov, str(e)[:100])
                continue
            scored = []
            for c in cands:
                sc, n = relevance(q, c.get("text", ""))
                need = n if n <= 2 else n - 1  # most of the query's real words must appear in the photo's title/tags
                if n == 0 or sc >= need:
                    scored.append((sc, c))
            scored.sort(key=lambda x: -x[0])
            for _, c in scored:
                if c["page"] in used:
                    continue
                path = os.path.join(pdir, slugify(q, 40) + ".jpg")
                try:
                    _download(c["url"], path, s)
                except Exception:
                    continue
                idx[q] = dict(path=path, credit=c["credit"], page=c["page"], provider=prov, license=c["license"])
                used.add(c["page"])
                break
            if idx[q]:
                break
            time.sleep(0.3)
        if not idx[q]:
            log.warning("no free photo found for %r; an illustrated card is drawn instead", q)
        with open(idx_path, "w") as f:  # save after every query so an interrupted run resumes
            json.dump(idx, f, indent=1)
    with open(idx_path, "w") as f:
        json.dump(idx, f, indent=1)
    return idx
