"""Upload module tests: request building and the publish flow against a fake HTTP session (no network)."""
import datetime
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import upload as U  # noqa: E402

CFG = {"video": {"category_id": "26", "language": "en", "made_for_kids": False, "synthetic_media": True},
       "review_delay_hours": 24, "review_mode": False, "channel": {"channel_id": "UCRMm5SUW7e9lhPBwBRumJAg"}}
META = {"title": "Mounting Solar Panels 3 Ways", "description": "desc\n0:00 Intro", "tags": ["solar", "off grid"]}


class Resp:
    def __init__(self, status=200, body=None, headers=None, text=None):
        self.status_code = status; self._b = body or {}; self.headers = headers or {}
        self.text = text if text is not None else json.dumps(self._b)

    def json(self):
        return self._b


class FakeSession:
    """Records every request and answers like the YouTube API would."""

    def __init__(self, channel="UCRMm5SUW7e9lhPBwBRumJAg", thumb_status=200, playlists=None):
        self.calls = []; self.channel = channel; self.thumb_status = thumb_status; self.playlists = playlists or []

    def post(self, url, data=None, timeout=None, **kw):
        self.calls.append(("POST", url, data, kw)); return Resp(200, {"access_token": "AT", "expires_in": 3600})

    def put(self, url, headers=None, data=None, timeout=None):
        self.calls.append(("PUT", url, headers, len(data or b"")))
        return Resp(200, {"id": "VID123"})

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def request(self, method, url, headers=None, params=None, data=None, timeout=None, **kw):
        self.calls.append((method, url, params, data, headers))
        if url.endswith("/channels"):
            return Resp(200, {"items": [{"id": self.channel, "snippet": {"title": "Off-Grid Basics"}}]})
        if url.endswith("/upload/youtube/v3/videos"):
            return Resp(200, {}, {"Location": "https://upload.example/session1"})
        if "thumbnails/set" in url:
            return Resp(self.thumb_status, {}, text="forbidden" if self.thumb_status == 403 else "{}")
        if url.endswith("/captions"):
            return Resp(200, {"id": "CAP1"})
        if url.endswith("/playlists") and method == "GET":
            return Resp(200, {"items": [{"id": pid, "snippet": {"title": t}} for pid, t in self.playlists]})
        if url.endswith("/playlists") and method == "POST":
            return Resp(200, {"id": "PLNEW"})
        if url.endswith("/playlistItems"):
            return Resp(200, {"id": "PI1"})
        return Resp(404, text="unexpected " + url)


class TestBuilders(unittest.TestCase):
    def test_public_resource(self):
        r = U.build_video_resource(META, CFG, review_mode=False)
        self.assertEqual(r["status"]["privacyStatus"], "public")
        self.assertNotIn("publishAt", r["status"])
        self.assertIs(r["status"]["containsSyntheticMedia"], True)
        self.assertIs(r["status"]["selfDeclaredMadeForKids"], False)
        self.assertEqual(r["snippet"]["categoryId"], "26")
        self.assertEqual(r["snippet"]["tags"], ["solar", "off grid"])
        self.assertEqual(r["snippet"]["defaultAudioLanguage"], "en")

    def test_review_mode_schedules_private(self):
        now = datetime.datetime(2027, 1, 4, 13, 5, 0, tzinfo=datetime.timezone.utc)
        r = U.build_video_resource(META, CFG, review_mode=True, now=now)
        self.assertEqual(r["status"]["privacyStatus"], "private")
        self.assertEqual(r["status"]["publishAt"], "2027-01-05T13:05:00Z")

    def test_title_and_description_limits(self):
        r = U.build_video_resource({"title": "x" * 150, "description": "y" * 6000, "tags": []}, CFG)
        self.assertEqual(len(r["snippet"]["title"]), 100)
        self.assertEqual(len(r["snippet"]["description"]), 5000)

    def test_multipart(self):
        body, ctype = U.build_multipart({"snippet": {"videoId": "V"}}, b"1\n00:00:00,000 --> 00:00:01,000\nHi\n", "application/octet-stream", boundary="BND")
        self.assertEqual(ctype, "multipart/related; boundary=BND")
        self.assertTrue(body.startswith(b"--BND\r\nContent-Type: application/json"))
        self.assertIn(b'"videoId": "V"', body)
        self.assertIn(b"Hi\n\r\n--BND--\r\n", body)

    def test_playlist_and_item(self):
        self.assertEqual(U.build_playlist_resource("Power Without the Grid", "d")["status"]["privacyStatus"], "public")
        it = U.build_playlist_item("PL1", "V1")
        self.assertEqual(it["snippet"]["resourceId"], {"kind": "youtube#video", "videoId": "V1"})

    def test_token_request(self):
        self.assertEqual(U.token_request("a", "b", "c")["grant_type"], "refresh_token")


class TestPublishFlow(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        for name, data in (("final.mp4", b"\0" * 1000), ("thumbnail.png", b"PNG"), ("captions.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHi\n")):
            with open(os.path.join(self.d, name), "wb") as f:
                f.write(data)
        self.topic = {"series_name": "Power Without the Grid", "series_number": 2, "episode": 4, "playlist_title": "Power Without the Grid"}

    def test_full_flow_creates_playlist(self):
        s = FakeSession()
        yt = U.YouTube("cid", "sec", "rt", session=s)
        out = U.publish(self.d, META, self.topic, CFG, {}, yt=yt)
        self.assertEqual(out["video_id"], "VID123")
        self.assertEqual(out["playlist_id"], "PLNEW")
        self.assertTrue(out["thumbnail"]); self.assertTrue(out["captions"]); self.assertTrue(out["playlist_added"])
        init = [c for c in s.calls if c[0] == "POST" and c[1].endswith("/upload/youtube/v3/videos")][0]
        self.assertEqual(init[2], {"uploadType": "resumable", "part": "snippet,status"})
        body = json.loads(init[3]); self.assertEqual(body["status"]["privacyStatus"], "public")
        self.assertEqual(init[4]["X-Upload-Content-Length"], "1000")
        self.assertEqual(init[4]["Authorization"], "Bearer AT")
        put = [c for c in s.calls if c[0] == "PUT"][0]
        self.assertEqual(put[2]["Content-Range"], "bytes 0-999/1000")

    def test_existing_playlist_reused_and_thumbnail_403_skipped(self):
        s = FakeSession(thumb_status=403, playlists=[("PLOLD", "power without the grid")])
        out = U.publish(self.d, META, self.topic, CFG, {}, yt=U.YouTube("c", "s", "r", session=s))
        self.assertEqual(out["playlist_id"], "PLOLD")
        self.assertFalse(out["thumbnail"])
        self.assertFalse(any(c[0] == "POST" and c[1].endswith("/playlists") for c in s.calls))

    def test_wrong_channel_refused(self):
        s = FakeSession(channel="UCsomeoneelse")
        with self.assertRaises(U.YouTubeError):
            U.publish(self.d, META, self.topic, CFG, {}, yt=U.YouTube("c", "s", "r", session=s))
        self.assertFalse(any(c[0] == "PUT" for c in s.calls))

    def test_missing_secrets(self):
        for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
            os.environ.pop(k, None)
        with self.assertRaises(U.YouTubeError):
            U.YouTube(session=FakeSession()).auth()


if __name__ == "__main__":
    unittest.main()
