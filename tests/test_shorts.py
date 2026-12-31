"""Shorts product tests (offline): script validation, captions, shot plan, metadata, queue dedupe, Gemini daily cap,
weekday routing, the Shorts upload request, and that every drawing / sound / frame path produces output."""
import datetime
import json
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import yaml  # noqa: E402

from src.config import ROOT, load_config  # noqa: E402
from src.shorts import script as S  # noqa: E402
from src.shorts.mock import sample_script  # noqa: E402

CFG = load_config()


def fake_vt(script, per_word=0.3, gap=0.1):
    words, spans, t = [], [], 0.0
    for i, b in enumerate(script["beats"]):
        a = t
        for w in b["text"].split():
            words.append(dict(w=w.strip(".,?!:"), t=round(t, 3), d=per_word * 0.9, beat=i)); t += per_word
        spans.append([a, t]); t += gap
    return dict(engine="test", voice_len=t, spans=spans, words=words)


class TestScript(unittest.TestCase):
    def test_mock_valid(self):
        s, probs = S.validate(sample_script(), CFG)
        self.assertEqual(probs, [])
        self.assertTrue(130 <= s["word_count"] <= 175, s["word_count"])
        self.assertIn("follow", s["beats"][-1]["text"].lower())
        self.assertGreaterEqual(len(s["sources"]), 2)

    def test_problems_found(self):
        raw = {"title": "x", "beats": [{"text": "What if the Moon vanished tonight?", "image": "moon"}] * 3, "sources": []}
        s, probs = S.validate(raw, CFG)
        self.assertTrue(any("too short" in p for p in probs))
        self.assertTrue(any("follow" in p for p in probs))
        self.assertTrue(any("sources" in p for p in probs))

    def test_cleaning_and_defaults(self):
        raw = sample_script(); raw["beats"][0]["motion"] = "spin"; raw["beats"][0]["text"] = "~8 minutes & counting #wow"
        raw["sources"] = ["NASA page - https://science.nasa.gov/sun/facts/"]
        s, _ = S.validate(raw, CFG)
        self.assertEqual(s["beats"][0]["motion"], "push_in")
        self.assertEqual(s["beats"][0]["text"], "about 8 minutes and counting wow")
        self.assertEqual(s["sources"][0]["url"], "https://science.nasa.gov/sun/facts/")
        self.assertEqual(S.validate(raw, CFG)[0]["seed"], s["seed"])  # deterministic seed

    def test_check_sources_drops_404_keeps_unreachable(self):
        class R:
            def __init__(self, c): self.status_code = c
            def close(self): pass

        class Sess:
            def get(self, url, **kw):
                if "dead" in url: return R(404)
                if "down" in url: raise OSError("timeout")
                return R(200)
        out = S.check_sources([dict(title="a", url="https://x/ok"), dict(title="b", url="https://x/dead"),
                               dict(title="c", url="https://x/down"), dict(title="d", url="https://vertexaisearch.cloud.google.com/r/1")], session=Sess())
        self.assertEqual([o["title"] for o in out], ["a", "c"])


class TestGeminiFlow(unittest.TestCase):
    def test_research_script_factcheck(self):
        mock = sample_script()

        class Gem:
            calls = 0

            def generate(self, prompt, models, json_mode=False, search=False, **kw):
                Gem.calls += 1
                if search or "Research notes" in prompt:
                    return "notes: CME arrives in about 17.6 hours (1859).", "m", {}
                if "fact-checker" in prompt:
                    fixed = json.loads(json.dumps(mock)); fixed["beats"][7]["text"] = "About seventeen hours later, it slams into Earth's magnetic field."
                    return json.dumps({"verdict": "fixed", "changes": ["softened arrival time"], "script": fixed}), "m", {}
                return json.dumps(mock), "m", {}
        topic = {"title": "What if a Carrington-level solar storm hit Earth today?", "angle": "x"}
        notes = S.research(Gem(), topic, CFG)
        script = S.write_script(Gem(), topic, notes, CFG)
        fixed, changes = S.fact_check(Gem(), script, notes, CFG)
        self.assertEqual(Gem.calls, 3)
        self.assertEqual(changes, ["softened arrival time"])
        self.assertIn("slams", fixed["beats"][7]["text"])
        self.assertEqual(fixed["seed"], script["seed"])


class TestCaptionsAndPlan(unittest.TestCase):
    def test_attach_punct_and_groups(self):
        from src.shorts.render import attach_punct, caption_groups
        beats = [{"text": "In 1859, telegraph wires sparked."}]
        words = [dict(w="In 1859", t=0.1, d=1.0, beat=0), dict(w="telegraph", t=1.4, d=0.4, beat=0),
                 dict(w="wires", t=1.9, d=0.3, beat=0), dict(w="sparked", t=2.3, d=0.4, beat=0)]
        g = caption_groups(attach_punct(words, beats))
        self.assertEqual([x["text"] for x in g], ["In 1859,", "telegraph wires", "sparked."])
        self.assertTrue(all(a["t1"] <= b["t0"] + 1e-6 for a, b in zip(g, g[1:])))

    def test_plan_shots(self):
        from src.shorts.pipeline import plan_shots
        s, _ = S.validate(sample_script(), CFG)
        s["beats"][3]["text"] = " ".join(["word"] * 16)  # a long beat must be split into two framings
        vt = fake_vt(s)
        plan = plan_shots(s, vt, [f"/x/shot{i:02d}.png" for i in range(1, 18)], CFG)
        shots = plan["shots"]
        self.assertGreater(len(shots), len(s["beats"]))
        self.assertFalse(shots[0]["cut"])
        for a, b in zip(shots, shots[1:]):
            self.assertEqual(a["f0"] + a["nframes"], b["f0"])  # frame-contiguous
        self.assertAlmostEqual(plan["total"], vt["voice_len"] + 0.85, delta=0.1)
        self.assertTrue(all(sh["nframes"] / 30 <= 4.2 for sh in shots))
        self.assertTrue(plan["captions"])

    def test_metadata(self):
        from src.shorts.pipeline import metadata
        s, _ = S.validate(sample_script(), CFG)
        m = metadata(s, CFG, "sd-turbo", "edge-tts en-US-AndrewNeural", "https://www.youtube.com/playlist?list=PL1")
        self.assertTrue(m["title"].endswith("#Shorts")); self.assertLessEqual(len(m["title"]), 100)
        self.assertIn("science.nasa.gov", m["description"]); self.assertIn("#Shorts", m["description"])
        self.assertIn("Stable Diffusion Turbo", m["description"]); self.assertNotIn("<", m["description"])
        self.assertLessEqual(len(m["description"].encode()), 5000)


class TestQueue(unittest.TestCase):
    def test_seed_queue(self):
        q = yaml.safe_load(open(os.path.join(ROOT, "shorts_topics.yaml")))
        self.assertIsInstance(q["queue"], list)  # shrinks as Shorts post; the app refills it itself
        for t in q["queue"]:
            self.assertTrue(t["title"].lower().startswith("what if"))
            self.assertTrue(t["sources"] and all(x["url"].startswith("https://") for x in t["sources"]))

    def test_duplicates_and_refill(self):
        from src.shorts import topics as T
        self.assertTrue(T.is_duplicate("What if the Moon disappeared?", ["What if the Moon suddenly disappeared?"]))
        self.assertFalse(T.is_duplicate("What if Yellowstone erupted?", ["What if the Moon suddenly disappeared?"]))

        class Gem:
            def generate(self, prompt, models, **kw):
                return json.dumps({"ideas": [{"title": "What if the Moon suddenly vanished?", "angle": "dup", "sources": []},
                                             {"title": "What if Earth had rings like Saturn?", "angle": "new",
                                              "sources": [{"title": "Rings", "url": "https://en.wikipedia.org/wiki/Ring_system"}]}]}), "m", {}
        q = {"queue": [{"title": "What if the Moon suddenly disappeared?"}]}
        added = T.refill(q, {"shorts": []}, CFG, Gem())
        self.assertEqual(added, 1)
        self.assertEqual(q["queue"][-1]["title"], "What if Earth had rings like Saturn?")


class TestGeminiCapAndRouting(unittest.TestCase):
    def test_daily_cap_blocks_before_network(self):
        from src.gemini import Gemini, GeminiError, google_day

        class NoNet:
            def post(self, *a, **k): raise AssertionError("network must not be used")
        g = Gemini(api_key="k", session=NoNet(), usage={google_day(): 15}, daily_cap=15, max_retries=0)
        with self.assertRaises(GeminiError):
            g.generate("hi", ["gemini-x"])

    def test_usage_counted(self):
        from src.gemini import Gemini, google_day

        class R:
            status_code = 200; text = ""
            def json(self): return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

        class Net:
            def post(self, *a, **k): return R()
        usage = {}
        g = Gemini(api_key="k", session=Net(), usage=usage, daily_cap=15)
        g.generate("a", ["m"]); g.generate("b", ["m"])
        self.assertEqual(usage[google_day()], 2)

    def test_product_for_today(self):
        from src.main import product_for_today
        mon = datetime.datetime(2027, 1, 4, 6, 0)
        self.assertEqual(product_for_today(mon), "run")
        self.assertEqual(product_for_today(mon + datetime.timedelta(days=1)), "short")
        self.assertEqual(product_for_today(mon + datetime.timedelta(days=6)), "short")


class TestShortUpload(unittest.TestCase):
    def test_publish_short(self):
        from tests.test_upload import FakeSession
        from src import upload as U
        d = tempfile.mkdtemp()
        for name, data in (("final.mp4", b"\0" * 500), ("captions.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHi\n")):
            open(os.path.join(d, name), "wb").write(data)
        s = FakeSession()
        meta = {"title": "What If a Carrington Solar Storm Hit Today? #Shorts", "description": "d #Shorts", "tags": ["what if"]}
        out = U.publish_short(d, meta, dict(CFG, review_mode=False), {}, yt=U.YouTube("c", "s", "r", session=s))
        self.assertEqual(out["video_id"], "VID123"); self.assertEqual(out["playlist_id"], "PLNEW")
        init = [c for c in s.calls if c[0] == "POST" and c[1].endswith("/upload/youtube/v3/videos")][0]
        body = json.loads(init[3])
        self.assertEqual(body["snippet"]["categoryId"], "28")
        self.assertIs(body["status"]["containsSyntheticMedia"], True)
        self.assertEqual(body["status"]["privacyStatus"], "public")
        self.assertFalse(any("thumbnails" in c[1] for c in s.calls))
        pl = [c for c in s.calls if c[0] == "POST" and c[1].endswith("/playlists")][0]
        self.assertEqual(json.loads(pl[3])["snippet"]["title"], "What If…")

    def test_review_mode_private(self):
        from src import upload as U
        r = U.build_video_resource({"title": "t", "description": "d", "tags": []}, U.shorts_cfg(CFG), review_mode=True)
        self.assertEqual(r["status"]["privacyStatus"], "private"); self.assertIn("publishAt", r["status"])


class TestDrawingSoundFrames(unittest.TestCase):
    def test_every_scene_draws(self):
        from PIL import ImageStat
        from src.shorts.scenes import SCENES, draw_scene
        for i, name in enumerate(SCENES):
            im = draw_scene(name, {"image": "test", "fx": "sparks"}, seed=i)
            self.assertEqual(im.size, (1080, 1920))
            self.assertGreater(ImageStat.Stat(im.convert("L")).stddev[0], 8, name)

    def test_sounds(self):
        import numpy as np
        from src.shorts.audio import music_bed, sfx
        for k in ["whoosh", "boom", "rumble", "riser", "zap", "glitch", "alarm", "wind", "heartbeat", "shimmer", "hit"]:
            x = sfx(k, 3)
            self.assertGreater(len(x), 1000, k); self.assertGreater(np.max(np.abs(x)), 0.2, k)
        m, info = music_bed(4.0, seed=2)
        self.assertEqual(m.shape, (4 * 48000, 2)); self.assertGreater(np.sqrt(np.mean(m ** 2)), 0.02)

    def test_frame_with_fallback_image(self):
        from PIL import ImageStat
        from src.shorts import render as R
        from src.shorts.scenes import draw_scene
        d = tempfile.mkdtemp(); p = os.path.join(d, "a.png"); draw_scene("power_lines", {"fx": "sparks"}, 1).save(p)
        st = dict(vig=R.vignette(), caps=R.Captions([dict(text="Four pins.", t0=0.0, t1=2.0)]))
        for fx, mo in (("sparks", "push_in"), ("aurora", "pan_up"), ("glitch", "tilt"), ("snow", "shake")):
            shot = dict(idx=1, t0=0.0, nframes=60, motion=mo, fx=fx, sfx="boom", cut=True, sub=0)
            img = R.prep_image(p, "fire")
            fxl = R.Particles(fx, 3, 2.0) if fx in R.Particles.KIND else None
            aur = R.aurora_layer(1) if fx == "aurora" else None
            fr = R.frame_at(st, shot, img, fxl, aur, 20)
            self.assertEqual(fr.size, (1080, 1920))
            self.assertGreater(ImageStat.Stat(fr.convert("L")).stddev[0], 10)

    def test_shot_prompt(self):
        from src.shorts.images import shot_prompt
        p = shot_prompt({"image": "man looking at the sky", "has_character": True}, {"character": "a cartoon man"}, "3D cartoon")
        self.assertTrue(p.startswith("medium close-up")); self.assertTrue(p.endswith("3D cartoon"))

    @unittest.skipUnless(__import__("importlib").util.find_spec("torch"), "torch not installed")
    def test_safetensors_reader(self):
        import numpy as np
        from src.shorts.images import iter_safetensors
        a = np.arange(6, dtype=np.float16).reshape(2, 3)
        hdr = json.dumps({"w": {"dtype": "F16", "shape": [2, 3], "data_offsets": [0, a.nbytes]}}).encode()
        p = os.path.join(tempfile.mkdtemp(), "t.safetensors")
        open(p, "wb").write(struct.pack("<Q", len(hdr)) + hdr + a.tobytes())
        (k, t), = list(iter_safetensors(p))
        self.assertEqual(k, "w"); self.assertEqual(str(t.dtype), "torch.float32"); self.assertEqual(float(t[1, 2]), 5.0)


if __name__ == "__main__":
    unittest.main()
