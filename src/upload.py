"""Step 7: publish to YouTube with the Data API v3 (plain HTTPS, OAuth refresh token from GitHub Secrets).

videos.insert (resumable) -> thumbnails.set (skipped if the channel can't use custom thumbnails)
-> captions.insert (English SRT) -> playlist (found or created) -> playlistItems.insert.
Request bodies are built by pure functions so they are unit-tested without the network."""
import datetime
import json
import os
import time
import uuid

import requests

from .config import log

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD_API = "https://www.googleapis.com/upload/youtube/v3"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl"]
CHUNK = 8 * 1024 * 1024


class YouTubeError(RuntimeError):
    pass


# ---------------- pure request builders (unit tested) ----------------
def build_video_resource(meta, cfg, review_mode=False, now=None):
    v = cfg["video"]
    status = {"privacyStatus": "public", "selfDeclaredMadeForKids": bool(v.get("made_for_kids", False)),
              "containsSyntheticMedia": bool(v.get("synthetic_media", True)), "embeddable": True, "license": "youtube",
              "publicStatsViewable": True}
    if review_mode:
        now = now or datetime.datetime.now(datetime.timezone.utc)
        at = (now + datetime.timedelta(hours=cfg.get("review_delay_hours", 24))).replace(microsecond=0)
        status["privacyStatus"] = "private"
        status["publishAt"] = at.strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"snippet": {"title": meta["title"][:100], "description": meta["description"][:5000], "tags": meta.get("tags", []),
                        "categoryId": str(v.get("category_id", "26")), "defaultLanguage": v.get("language", "en"),
                        "defaultAudioLanguage": v.get("language", "en")},
            "status": status}


def build_multipart(metadata, data, mime, boundary=None):
    """multipart/related body for captions.insert. Returns (body_bytes, content_type)."""
    boundary = boundary or "autopilot" + uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(metadata)}\r\n"
            f"--{boundary}\r\nContent-Type: {mime}\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/related; boundary={boundary}"


def build_caption_resource(video_id, language="en", name="English"):
    return {"snippet": {"videoId": video_id, "language": language, "name": name, "isDraft": False}}


def build_playlist_resource(title, description, privacy="public"):
    return {"snippet": {"title": title[:150], "description": description[:5000], "defaultLanguage": "en"},
            "status": {"privacyStatus": privacy}}


def build_playlist_item(playlist_id, video_id):
    return {"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}


def token_request(client_id, client_secret, refresh_token):
    return {"client_id": client_id, "client_secret": client_secret, "refresh_token": refresh_token, "grant_type": "refresh_token"}


# ---------------- client ----------------
class YouTube:
    def __init__(self, client_id=None, client_secret=None, refresh_token=None, session=None, access_token=None):
        self.s = session or requests.Session()
        self.cid = client_id or os.environ.get("YT_CLIENT_ID", "")
        self.csec = client_secret or os.environ.get("YT_CLIENT_SECRET", "")
        self.rt = refresh_token or os.environ.get("YT_REFRESH_TOKEN", "")
        self.token = access_token

    def auth(self):
        if self.token:
            return self.token
        if not (self.cid and self.csec and self.rt):
            raise YouTubeError("YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN secrets are not set")
        r = self.s.post(TOKEN_URL, data=token_request(self.cid, self.csec, self.rt), timeout=30)
        if r.status_code != 200:
            hint = (" The refresh token was revoked or expired. If the OAuth consent screen is still in 'Testing', tokens die after "
                    "7 days: publish it to Production and run get_token.py again." if "invalid_grant" in r.text else "")
            raise YouTubeError(f"token refresh failed: HTTP {r.status_code} {r.text[:200]}.{hint}")
        self.token = r.json()["access_token"]
        return self.token

    def _h(self, extra=None):
        h = {"Authorization": f"Bearer {self.auth()}"}
        h.update(extra or {})
        return h

    def _req(self, method, url, retries=4, headers=None, **kw):
        delay = 5
        for attempt in range(retries + 1):
            try:
                r = self.s.request(method, url, headers=self._h(headers), timeout=120, **kw)
            except requests.RequestException as e:
                if attempt == retries: raise YouTubeError(str(e))
                time.sleep(delay); delay *= 2; continue
            if r.status_code in (500, 502, 503, 504) and attempt < retries:
                time.sleep(delay); delay *= 2; continue
            return r
        raise YouTubeError("retries exhausted")

    def my_channel(self):
        r = self._req("GET", f"{API}/channels", params={"part": "id,snippet,status", "mine": "true"})
        if r.status_code != 200:
            raise YouTubeError(f"channels.list failed: {r.status_code} {r.text[:300]}")
        items = r.json().get("items", [])
        return items[0] if items else None

    def upload_video(self, path, resource):
        size = os.path.getsize(path)
        r = self._req("POST", f"{UPLOAD_API}/videos", params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
                               "X-Upload-Content-Length": str(size)}, data=json.dumps(resource))
        if r.status_code != 200 or "Location" not in r.headers:
            raise YouTubeError(f"videos.insert init failed: {r.status_code} {r.text[:500]}")
        loc = r.headers["Location"]; pos = 0; fails = 0
        with open(path, "rb") as f:
            while True:
                f.seek(pos); chunk = f.read(CHUNK); end = pos + len(chunk) - 1
                try:
                    r = self.s.put(loc, headers={"Authorization": f"Bearer {self.auth()}", "Content-Length": str(len(chunk)),
                                                 "Content-Range": f"bytes {pos}-{end}/{size}"}, data=chunk, timeout=600)
                except requests.RequestException as e:
                    r = None; err = str(e)
                if r is not None and r.status_code in (200, 201):
                    vid = r.json()["id"]; log.info("uploaded video id %s", vid); return vid
                if r is not None and r.status_code == 308:
                    rng = r.headers.get("Range"); pos = int(rng.split("-")[1]) + 1 if rng else 0; fails = 0
                    continue
                fails += 1
                if fails > 6:
                    raise YouTubeError(f"upload failed: {r.status_code if r is not None else err} {r.text[:300] if r is not None else ''}")
                time.sleep(5 * fails)
                q = self.s.put(loc, headers={"Authorization": f"Bearer {self.auth()}", "Content-Range": f"bytes */{size}", "Content-Length": "0"}, timeout=60)
                if q.status_code in (200, 201):
                    return q.json()["id"]
                rng = q.headers.get("Range"); pos = int(rng.split("-")[1]) + 1 if (q.status_code == 308 and rng) else 0

    def set_thumbnail(self, video_id, png_path):
        with open(png_path, "rb") as f:
            data = f.read()
        r = self._req("POST", f"{UPLOAD_API}/thumbnails/set", params={"videoId": video_id, "uploadType": "media"},
                      headers={"Content-Type": "image/png" if png_path.endswith(".png") else "image/jpeg"}, data=data)
        if r.status_code == 200:
            return True
        log.warning("custom thumbnail skipped (%s): %s", r.status_code,
                    "channel not phone-verified for custom thumbnails" if r.status_code == 403 else r.text[:200])
        return False

    def insert_captions(self, video_id, srt_path, language="en"):
        with open(srt_path, "rb") as f:
            srt = f.read()
        body, ctype = build_multipart(build_caption_resource(video_id, language), srt, "application/octet-stream")
        r = self._req("POST", f"{UPLOAD_API}/captions", params={"part": "snippet", "uploadType": "multipart"},
                      headers={"Content-Type": ctype}, data=body)
        if r.status_code != 200:
            log.warning("captions upload failed (%s): %s", r.status_code, r.text[:300]); return False
        return True

    def find_playlist(self, title):
        token = None
        for _ in range(10):
            params = {"part": "snippet", "mine": "true", "maxResults": 50}
            if token: params["pageToken"] = token
            r = self._req("GET", f"{API}/playlists", params=params)
            if r.status_code != 200:
                raise YouTubeError(f"playlists.list failed: {r.status_code} {r.text[:300]}")
            j = r.json()
            for it in j.get("items", []):
                if it["snippet"]["title"].strip().lower() == title.strip().lower():
                    return it["id"]
            token = j.get("nextPageToken")
            if not token:
                return None
        return None

    def create_playlist(self, title, description):
        r = self._req("POST", f"{API}/playlists", params={"part": "snippet,status"}, headers={"Content-Type": "application/json"},
                      data=json.dumps(build_playlist_resource(title, description)))
        if r.status_code != 200:
            raise YouTubeError(f"playlists.insert failed: {r.status_code} {r.text[:300]}")
        return r.json()["id"]

    def add_to_playlist(self, playlist_id, video_id):
        r = self._req("POST", f"{API}/playlistItems", params={"part": "snippet"}, headers={"Content-Type": "application/json"},
                      data=json.dumps(build_playlist_item(playlist_id, video_id)))
        if r.status_code != 200:
            log.warning("playlistItems.insert failed (%s): %s", r.status_code, r.text[:300]); return False
        return True


def publish(ep_dir, meta, topic, cfg, known_playlists=None, yt=None):
    """Full publish flow. Returns dict(video_id, privacy, publish_at, playlist_id, thumbnail, captions)."""
    yt = yt or YouTube()
    ch = yt.my_channel()
    want = cfg["channel"].get("channel_id")
    if not ch:
        raise YouTubeError("the authorised Google account has no YouTube channel")
    if want and ch["id"] != want:
        raise YouTubeError(f"token is for channel {ch['id']} ({ch['snippet'].get('title')}), not {want}. Re-run get_token.py and pick Off-Grid Basics.")
    res = build_video_resource(meta, cfg, cfg.get("review_mode", False))
    vid = yt.upload_video(os.path.join(ep_dir, "final.mp4"), res)
    out = dict(video_id=vid, privacy=res["status"]["privacyStatus"], publish_at=res["status"].get("publishAt"), title=meta["title"])
    out["thumbnail"] = yt.set_thumbnail(vid, os.path.join(ep_dir, "thumbnail.png"))
    out["captions"] = yt.insert_captions(vid, os.path.join(ep_dir, "captions.srt"))
    title = topic.get("playlist_title") or topic["series_name"]
    pl = (known_playlists or {}).get(title) or yt.find_playlist(title)
    if not pl:
        pl = yt.create_playlist(title, f"{topic['series_name']}: a 5-part Off-Grid Basics series. Each episode compares 3 ways to reach the same goal.")
        log.info("created playlist %s (%s)", title, pl)
    out["playlist_id"] = pl
    out["playlist_added"] = yt.add_to_playlist(pl, vid)
    return out


def shorts_cfg(cfg):
    """The cfg view build_video_resource needs for a Short (category, synthetic media, kids flag from the shorts section)."""
    sh = cfg["shorts"]
    return dict(cfg, video=dict(cfg["video"], category_id=str(sh.get("category_id", "28")),
                                synthetic_media=bool(sh.get("synthetic_media", True)),
                                made_for_kids=bool(sh.get("made_for_kids", False))))


def publish_short(ep_dir, meta, cfg, known_playlists=None, yt=None):
    """Upload a vertical Short (YouTube treats vertical/square videos up to 3 minutes as Shorts; ours are under 60 s
    and carry #Shorts). No custom thumbnail (YouTube ignores API thumbnails on Shorts). Captions + the What If… playlist."""
    yt = yt or YouTube()
    ch = yt.my_channel()
    want = cfg["channel"].get("channel_id")
    if not ch:
        raise YouTubeError("the authorised Google account has no YouTube channel")
    if want and ch["id"] != want:
        raise YouTubeError(f"token is for channel {ch['id']} ({ch['snippet'].get('title')}), not {want}. Re-run get_token.py and pick Off-Grid Basics.")
    scfg = shorts_cfg(cfg)
    res = build_video_resource(meta, scfg, cfg.get("review_mode", False))
    vid = yt.upload_video(os.path.join(ep_dir, "final.mp4"), res)
    out = dict(video_id=vid, privacy=res["status"]["privacyStatus"], publish_at=res["status"].get("publishAt"), title=meta["title"])
    out["captions"] = yt.insert_captions(vid, os.path.join(ep_dir, "captions.srt"))
    title = cfg["shorts"].get("playlist_title", "What If…")
    pl = (known_playlists or {}).get(title) or yt.find_playlist(title)
    if not pl:
        pl = yt.create_playlist(title, cfg["shorts"].get("playlist_description",
                                "What would happen if…? Science scenario Shorts from Off-Grid Basics, with sources in every description."))
        log.info("created playlist %s (%s)", title, pl)
    out["playlist_id"] = pl
    out["playlist_added"] = yt.add_to_playlist(pl, vid)
    return out
