"""Optional Facebook Page posting (free, Meta Graph API).

Shorts go up as Page Reels, long videos as Page videos. Needs the GitHub secret FB_PAGE_TOKEN
(a non-expiring Page access token with pages_manage_posts, pages_read_engagement, publish_video).
FB_PAGE_ID is optional: the Page id is read from the token. A Facebook failure never stops the run:
the YouTube upload has already happened, so it only logs a warning.
"""
import logging
import os
import time

import requests

log = logging.getLogger("autopilot")


def _cfg(cfg):
    fb = (cfg or {}).get("facebook", {}) or {}
    return dict(enabled=fb.get("enabled", True), version=fb.get("api_version", "v24.0"),
                shorts_as_reels=fb.get("shorts_as_reels", True), long_videos=fb.get("long_videos", True))


def _token():
    return (os.environ.get("FB_PAGE_TOKEN") or "").strip()


def _page_id(tok, ver):
    pid = (os.environ.get("FB_PAGE_ID") or "").strip()
    if pid:
        return pid
    r = requests.get(f"https://graph.facebook.com/{ver}/me", params={"fields": "id,name", "access_token": tok}, timeout=30)
    r.raise_for_status()
    j = r.json()
    log.info("facebook: posting as Page %s (%s)", j.get("name"), j.get("id"))
    return j["id"]


def _err(r):
    try:
        e = r.json().get("error", {})
        return f"{r.status_code} {e.get('type', '')}: {e.get('message', '')}"[:300]
    except Exception:
        return f"{r.status_code} {r.text[:300]}"


def post_reel(video_path, description, cfg):
    """Publish a vertical video as a Page Reel. Returns dict(fb_video_id, fb_url) or {} if skipped/failed."""
    c = _cfg(cfg); tok = _token()
    if not (c["enabled"] and c["shorts_as_reels"] and tok):
        log.info("facebook: skipped (no FB_PAGE_TOKEN or turned off in config.yaml)")
        return {}
    try:
        ver = c["version"]; pid = _page_id(tok, ver)
        base = f"https://graph.facebook.com/{ver}/{pid}/video_reels"
        r = requests.post(base, data={"upload_phase": "start", "access_token": tok}, timeout=60)
        if not r.ok:
            raise RuntimeError("start " + _err(r))
        vid = r.json()["video_id"]
        up_url = r.json().get("upload_url") or f"https://rupload.facebook.com/video-upload/{ver}/{vid}"
        size = os.path.getsize(video_path)
        with open(video_path, "rb") as f:
            r = requests.post(up_url, data=f, timeout=600,
                              headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
        if not r.ok:
            raise RuntimeError("upload " + _err(r))
        r = requests.post(base, data={"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                      "description": description[:2200], "access_token": tok}, timeout=120)
        if not r.ok:
            raise RuntimeError("finish " + _err(r))
        # processing runs on Facebook's side; report status once if it's quick
        for _ in range(12):
            s = requests.get(f"https://graph.facebook.com/{ver}/{vid}", params={"fields": "status", "access_token": tok}, timeout=30)
            st = (s.json().get("status") or {}) if s.ok else {}
            if st.get("video_status") in ("ready", "error"):
                break
            time.sleep(10)
        log.info("facebook: Reel posted, video id %s (status %s)", vid, st.get("video_status", "processing"))
        return dict(fb_video_id=vid, fb_url=f"https://www.facebook.com/reel/{vid}")
    except Exception as e:  # never fail the run
        log.warning("facebook: Reel not posted (%s)", e)
        return dict(fb_error=str(e)[:300])


def post_video(video_path, title, description, cfg):
    """Publish a regular (landscape) video to the Page. Returns dict(fb_video_id, fb_url) or {}."""
    c = _cfg(cfg); tok = _token()
    if not (c["enabled"] and c["long_videos"] and tok):
        log.info("facebook: skipped (no FB_PAGE_TOKEN or turned off in config.yaml)")
        return {}
    try:
        ver = c["version"]; pid = _page_id(tok, ver)
        with open(video_path, "rb") as f:
            r = requests.post(f"https://graph-video.facebook.com/{ver}/{pid}/videos", timeout=1800,
                              data={"title": title[:250], "description": description[:5000], "published": "true",
                                    "access_token": tok},
                              files={"source": ("video.mp4", f, "video/mp4")})
        if not r.ok:
            raise RuntimeError(_err(r))
        vid = r.json()["id"]
        log.info("facebook: video posted, id %s", vid)
        return dict(fb_video_id=vid, fb_url=f"https://www.facebook.com/{pid}/videos/{vid}")
    except Exception as e:
        log.warning("facebook: video not posted (%s)", e)
        return dict(fb_error=str(e)[:300])


def check_token(cfg=None):
    """Quick check used by `python -m src.facebook`: prints which Page the token posts to."""
    tok = _token()
    if not tok:
        print("FB_PAGE_TOKEN not set"); return 1
    ver = _cfg(cfg)["version"]
    r = requests.get(f"https://graph.facebook.com/{ver}/me", params={"fields": "id,name", "access_token": tok}, timeout=30)
    print(r.status_code, r.text[:300])
    return 0 if r.ok else 1


if __name__ == "__main__":
    raise SystemExit(check_token())
