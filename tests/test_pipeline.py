"""Offline tests: script validation, cue matching, JSON parsing, metadata, and one frame of every template."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.gemini import parse_json  # noqa: E402
from src.mock import sample_script  # noqa: E402
from src.schema import TEMPLATES, find_cue, validate  # noqa: E402


class TestSchema(unittest.TestCase):
    def test_full_sample_is_valid(self):
        s, probs = validate(sample_script(False))
        self.assertEqual(probs, [])
        self.assertGreaterEqual(s["word_count"], 1000)

    def test_missing_parts_reported(self):
        s, probs = validate({"scenes": [{"template": "title_card", "narration": "Hello there, this is a test scene.", "params": {"title": "T"}}]})
        self.assertTrue(any("comparison_table" in p for p in probs))
        self.assertTrue(any("safety" in p for p in probs))

    def test_cleaning(self):
        sc = {"template": "step_sequence", "narration": "First do this. Then do that.",
              "params": {"title": "x" * 200, "steps": [{"title": "A", "icon": "not-an-icon", "cue": "first do"}, {"title": "B", "icon": "drill"}]}}
        s, _ = validate({"scenes": [sc]}, full=False)
        p = s["scenes"][0]["params"]
        self.assertLessEqual(len(p["title"]), 40)
        self.assertEqual(p["steps"][0]["icon"], "gear")

    def test_unknown_template(self):
        s, probs = validate({"scenes": [{"template": "hologram", "narration": "Something long enough to count.", "params": {}}]}, full=False)
        self.assertTrue(any("unknown template" in p for p in probs))

    def test_find_cue(self):
        n = "Step one: call eight one one a few days ahead. Then dig."
        self.assertEqual(find_cue(n, "Call Eight One One"), n.index("call"))
        self.assertEqual(find_cue(n, "then dig"), n.index("Then"))
        self.assertEqual(find_cue(n, "nowhere to be found"), -1)

    def test_parse_json(self):
        self.assertEqual(parse_json('```json\n{"a": [1, 2,],}\n```'), {"a": [1, 2]})
        self.assertEqual(parse_json('Sure! Here it is: {"b": 1} hope that helps'), {"b": 1})


class TestTemplates(unittest.TestCase):
    def test_every_template_draws(self):
        import cairocffi as cairo
        from src.visuals.templates import TEMPLATES as DRAW, Scene, draw_frame
        self.assertEqual(set(DRAW), set(TEMPLATES))
        s, _ = validate(sample_script(True), full=False)
        seen = set()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1920, 1080); ctx = cairo.Context(surf)
        extra = {"photo": {"template": "photo", "narration": "A photo scene with a caption on it.", "params": {"photo_query": "x", "caption": "Hi"}}}
        scenes = s["scenes"] + [validate({"scenes": [extra["photo"]]}, full=False)[0]["scenes"][0]]
        for k, sc in enumerate(scenes):
            S = Scene(sc, 6.0, 0.35, 6.7, photos={}, ep={"series_name": "Test"}, index=k)
            for t in (0.0, 2.0, 6.5):
                draw_frame(ctx, t, S)
            seen.add(sc["template"])
        self.assertEqual(seen, set(TEMPLATES))


class TestMetadata(unittest.TestCase):
    def test_description(self):
        from src.metadata import build_metadata
        s, _ = validate(sample_script(False))
        tl = {"scenes": [{"start": i * 25.0} for i in range(len(s["scenes"]))]}
        m = build_metadata(s, tl, {"q": {"credit": "Photo by A on Pexels", "page": "https://pexels.com/1"}},
                           {"series_name": "Power Without the Grid"}, {"title": "Ep 3", "url": "https://youtu.be/x"})
        self.assertIn("0:00 Intro", m["description"])
        self.assertIn("Photo by A on Pexels", m["description"])
        self.assertIn("https://youtu.be/x", m["description"])
        self.assertNotIn("<", m["description"])
        self.assertLessEqual(sum(len(t) + 3 for t in m["tags"]), 500)
        self.assertIn("@offgridbasicsdiy", m["fb_post"])


if __name__ == "__main__":
    unittest.main()
