# Off-Grid Basics Autopilot

A free, standalone app that runs on GitHub Actions and posts to the **Off-Grid Basics** YouTube channel (@offgridbasicsdiy).
No paid services, no billing, no Hark needed. It makes two products:

- **Long videos** (Mon/Wed/Fri, ~6:00 AM Mountain): a faceless "3 ways" how-to episode, 6-12 minutes.
- **"What If…" Shorts** (Tue/Thu/Sat/Sun, ~6:00 AM Mountain): a vertical 45-59 s science-scenario story
  ("What if a Carrington-level solar storm hit today?") with AI illustrations, motion, captions, music and sound effects.
  See [the Shorts section](#what-if-shorts-tuethusatsun) below.

**New here? Read [SETUP.md](SETUP.md)** (step-by-step, about an hour, once).

## What each long-video run does

1. **Picks the next episode** from `topics.yaml` (Series 2 "Power Without the Grid", Eps 2–5 are queued). When the
   queue is empty it asks Gemini to plan a new 5-episode series on a topic not covered yet.
2. **Research** (1 Gemini call): prices, specs, safety. It tries Google Search grounding; if the free tier refuses,
   prices are worded "about $X, check current prices".
3. **Script** (1 Gemini call, +1 repair if needed): 20–28 scenes as JSON. Each scene = narration + one of 17
   animation templates + its settings, with "cue" words that time each animated element to the voice.
4. **Voice**: edge-tts `en-US-AndrewNeural` (with word timings). If edge-tts breaks, the whole episode is voiced with
   Piper (offline, free) instead.
5. **Photos** of every tool/part: Pexels → Wikimedia Commons → Openverse, with a relevance filter. Credits go in the
   description. A part with no good free photo gets a drawn icon card instead.
6. **Render**: every frame drawn in code (cairo), 1920×1080 at 30 fps, crossfades, two-pass loudness to −14 LUFS.
7. **Thumbnail, captions (SRT), description** (chapters, previous episode, playlist, sources, photo credits, AI note),
   tags, and a Facebook post text.
8. **Quality check**: 6–12 min, 1920×1080, 30 fps, −14 LUFS ±1.5, no blank scenes, captions + thumbnail present.
   Fails → nothing is uploaded and a GitHub issue (email) explains why.
9. **Upload** with the YouTube Data API: public (or private + scheduled 24 h later in review mode), Howto & Style,
   "altered or synthetic content" = yes, not made for kids, captions, custom thumbnail (skipped if the channel can't),
   added to the series playlist (created if missing).
10. **Saves state**: commits `published.json` + `topics.yaml`; keeps `final.mp4` + `fb_post.txt` as a 7-day download.

## "What If…" Shorts (Tue/Thu/Sat/Sun)

Style target: a fast narrated mini-story with a hook in the first 2 seconds, colourful 3D-cartoon pictures, a new shot every
2-3 seconds, constant camera motion, big word-by-word captions, a music bed with whooshes, booms and risers, loud and punchy.

1. **Topic** from `shorts_topics.yaml` (20 seeded scenarios with sources). When fewer than 5 are left, Gemini suggests 10 new
   ones; near-duplicates of anything posted or queued are thrown out (word-overlap check).
2. **Research** (1 Gemini call, Google Search grounding when the free tier allows it): mechanism, timeline, key numbers, a true
   twist fact, myths to avoid, sources.
3. **Script** (1 call, +1 repair at most): 130-160 words in 14-20 beats. Hook, then a timeline ("In the first eight minutes…
   about seventeen hours later… a week later…"), a twist, and "Follow for more what-ifs". Each beat carries an image prompt,
   camera motion, particle effect, sound effect, colour grade and a backup drawn scene.
4. **Fact-check** (1 call): a second pass that corrects or softens wrong, exaggerated or over-certain claims (keeps the shape).
5. **Sources**: the topic's sources + the script's are link-checked (dead 404 links dropped) and listed in the description.
   No working source = no upload.
6. **Voice**: edge-tts `en-US-AndrewNeural` at +12% (configurable), one clip per beat, with word timings. Piper if edge-tts breaks.
7. **Pictures**: **Stable Diffusion Turbo** run on the runner's CPU (1 step, 512x768, ~10-15 s per picture), with the tiny
   TAESD decoder. One style line for every shot plus one recurring character. If the model can't install, download or run,
   the remaining shots use **code-drawn cartoon scenes** (18 kinds: sun, Earth in space, satellite, radio tower, city lit/dark,
   power lines, aurora, character, volcano, ocean, moon, ice, dark home, asteroid, desert, storm, lab) so a Short always posts.
8. **Render** 1080x1920 @ 30 fps: Ken Burns push-ins/pull-outs/pans/tilt, shake on impacts, punch-in + flash on every cut, long
   beats split into a second framing, particles in 3 depth layers (sparks, embers, snow, ash, rain, dust, stars), aurora,
   glow, glitch, lightning, colour grades, vignette, bold white captions (numbers in yellow) with a black outline.
9. **Sound**: a minor-key music bed and all sound effects are synthesised by the code (numpy), so there is nothing to
   license: bass pulse, pad, arp, kick/hats; whooshes on cuts, booms/rumbles on impacts, risers into reveals, zaps, glitches,
   shimmer. Music ducks ~7 dB under the voice; loudness-normalised to -14 LUFS, true peak about -1.5 dBTP.
10. **QC**: 30-59.5 s, 1080x1920, 30 fps, -14 LUFS ±1.5, no blank shots, captions, sources, #Shorts.
11. **Upload**: public (or private + scheduled in review mode), category 28 Science & Technology (configurable), "altered or
    synthetic content" = yes, not made for kids, `#Shorts` in title and description, English captions, added to the
    **What If…** playlist (created if missing). Logged in `published.json` under `shorts`.

Mock Short: `python -m src.main short --mock` renders the built-in solar-storm story (`sample_short.mp4` was made this way,
with the AI pictures). `--images fallback` skips the model (drawn pictures, much faster).

## Animation templates for long videos (any topic can be drawn from these)

`title_card`, `three_ways_map`, `chapter_card`, `parts_grid` (photo cards pop in as named), `step_sequence`,
`flow_diagram` (power / water / heat / air / money), `bar_compare`, `calculation` (count-up), `cut_list`
(stock length, cuts, dimensions), `frame_diagram` (blueprint: rectangle, tilt frame, box), `timeline`, `checklist`
(safety style), `pros_cons`, `comparison_table`, `which_to_pick`, `end_card`, `photo` (max one per video, never for steps).
Plus 50 animated code-drawn icons (drill spins, saw cuts, sun turns, battery fills, ...).

## Files

```
config.yaml            settings (review_mode, models, voice, QC limits; `shorts:` section for the Shorts)
topics.yaml            long-video episode queue (edit freely)
shorts_topics.yaml     "What If…" Shorts queue (edit freely)
published.json         log of posted videos + Shorts + Gemini requests per day (written by the app)
get_token.py           one-time helper that creates the YouTube refresh token
.github/workflows/autopilot.yml   schedule (long Mon/Wed/Fri, Shorts Tue/Thu/Sat/Sun, 13:00 UTC) + "Run workflow" button
src/main.py            pipeline / command line
src/gemini.py          Gemini REST client: retries, backoff, model fallback + auto-discovery
src/research.py        research notes (Search grounding when allowed)
src/script.py          script prompt + one repair pass
src/schema.py          the template catalogue + validation/cleanup of the script JSON
src/topics.py          queue, series planner, published log
src/tts.py             edge-tts with word timings; Piper fallback
src/photos.py          Pexels / Wikimedia / Openverse + credits
src/timeline.py        scene timing, cue timing, captions, chapters
src/visuals/lib.py     drawing primitives;  icons.py  animated icons;  templates.py  the 17 templates
src/render.py          parallel, resumable frame rendering + audio + mux
src/thumbnail.py  src/metadata.py  src/qc.py  src/upload.py  src/mock.py
src/shorts/            the Shorts product: pipeline.py (flow, shot plan, metadata, QC), script.py (prompts, validation,
                       fact-check, link check), topics.py (queue, dedupe, refill), images.py (SD Turbo on CPU), scenes.py
                       (drawn fallback), render.py (motion, particles, captions), audio.py (voice, music, SFX, mix), mock.py
assets/fonts/          Montserrat (SIL Open Font License) for the Shorts captions
tests/                 unit tests (upload requests, schema, every template/scene draws, Shorts flow, Gemini cap)
sample_test.mp4        107 s long-video mock render
sample_short.mp4       55.7 s mock Short (solar storm), AI pictures, rendered in the build sandbox (re-encoded to
                       21 MB so the folder still uploads through GitHub's 25 MB browser limit)
```

## Commands (on any Linux/Mac with ffmpeg + Python 3.11+)

```
pip install -r requirements.txt
python -m src.main run --mock --short      # ~90 s sample video, no keys needed, never uploads
python -m src.main run --mock              # full-length sample
python -m src.main run --dry-run           # real script from Gemini, real render, no upload
python -m src.main run                     # the real thing
python -m src.main short --mock            # sample Short (drawn pictures unless the model packages are installed)
python -m src.main short --dry-run         # real Short from Gemini, not uploaded
python -m src.main auto                    # what the schedule does: long on Mon/Wed/Fri, Short on other days
python -m unittest discover -s tests
```
For AI pictures locally: `pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install -r requirements-shorts.txt`
(about 2.5 GB model download the first time).

`--budget N` stops starting new render chunks after N seconds (exit code 3); run again to continue.

## Free-tier fit (Dec 30 2026)

- **GitHub Actions**: a long-video run takes roughly 12–17 minutes (13 runs/month ≈ 160–220 min). A Short takes roughly
  9–13 minutes (setup + torch install ~2–3, model cache restore ~1 (first run: download ~2), Gemini ~1–2, pictures ~3–4,
  render ~1.5–2, upload ~0.5); ~17 Shorts/month ≈ 150–220 min. Together ≈ 310–440 min/month.
  Public repo: unlimited and free. Private repo: ~16–22% of the 2,000 free minutes. The model cache (~2.5 GB) fits the
  10 GB per-repo cache and stays warm because Shorts run 4 times a week.
  (Measured in the build sandbox, 2 ARM cores: 14 s per picture, 23 shots rendered in ~170 s; a 4-core runner is faster.)
- **Gemini** (both products share one counter, `gemini.daily_request_cap: 15` per Google day): long video 2 requests
  normally (up to ~4), Short 3 (research, script, fact-check; up to 4 with a repair), +1 now and then for a new series or
  new Shorts ideas. About **18 requests a week** normally, ~30 worst case, never more than ~5 on one day.
- **YouTube API**: about 2,100 of the default 10,000 daily quota units per long video, ~1,700 per Short (no thumbnail).
- **Pexels**: ~20–30 searches per video (free limit 200/hour).

## Licences (Shorts)

- **Pictures: Stable Diffusion Turbo** (`stabilityai/sd-turbo`), Stability AI Community License (July 5 2024): free for
  research, non-commercial **and commercial** use while you (and affiliates) make under US$1M a year; commercial users must
  **register (free) at stability.ai/community-license**; Stability's Acceptable Use Policy applies; you own the outputs as far
  as the law allows. Above $1M a year you would need an Enterprise licence. **TAESD** decoder (`madebyollin/taesd`): MIT.
- **Rejected:** SDXL Turbo (same licence, but ~3x slower on CPU); Pollinations' free no-key image URL (checked Dec 2026:
  watermark burned in, 768 px max, one image per 45 s, no clear commercial-use grant), so it is not used.
- **Music and sound effects:** generated by `src/shorts/audio.py` at render time (no samples, no third-party audio) -
  original to this app, nothing to license or credit. If you ever add your own tracks, keep their licence with them.
- **Captions font:** Montserrat, SIL Open Font License 1.1 (`assets/fonts/OFL.txt`).
- **Voice:** edge-tts (Microsoft Edge read-aloud, unofficial, see risks) or Piper (offline fallback; check the voice's
  model card for its licence).

## Known risks

- **edge-tts is unofficial** (it uses Microsoft Edge's read-aloud service). It can break without warning; the app then
  switches to the Piper voice for the whole episode, which sounds noticeably more robotic. `pip` picks up fixed
  edge-tts versions automatically.
- **Gemini free-tier limits and model names change often.** Model names are in `config.yaml`; the app also asks
  Google which models exist when a name disappears. Grounded price checks are not available on the free tier for
  newer models, so prices are usually phrased as estimates.
- **YouTube may treat mass-produced, templated AI videos as "inauthentic/reused content"** and refuse or remove
  monetization (YPP), even if the videos stay up. Varied topics, real usefulness, the AI disclosure and review mode
  help; it is not a guarantee.
- **Stock photos are matched by keywords**, so a photo can be loosely related. Pexels (with the free key) gives the
  best matches; weak matches are rejected and replaced by drawn icons.
- **Facts and prices are AI-written.** The script has safety rules built in, but nobody checks each video before it
  goes public unless you turn on `review_mode`.
- **Shorts accuracy:** scripts are AI-written. A research pass, a strict fact-check pass, conservative wording rules and a
  source link check reduce errors, but nobody reviews each Short before it goes public unless `review_mode` is on.
  Science Shorts get "well, actually" comments fast; review mode for the first couple of weeks is a good idea.
- **Shorts monetization:** templated AI Shorts (same structure, AI voice, AI pictures, synthetic music) are exactly what
  YouTube's "inauthentic / mass-produced content" rules target. Videos usually stay up, but YPP approval or Shorts
  revenue sharing can be refused. The AI-content disclosure is always set.
- **Image model quirks:** 1-step SD Turbo at 512 px sometimes duplicates a subject (two suns, two heads), keeps the
  character only roughly consistent, and is soft when zoomed to 1080x1920. Motion and grading hide some of it.
- **Hugging Face downloads:** the 2.5 GB model is downloaded anonymously once and cached; shared GitHub runner IPs can be
  throttled. Add a free `HF_TOKEN` secret if downloads fail; until then Shorts use drawn pictures.
- GitHub can delay scheduled runs, and disables schedules on repos with no activity for 60 days (each upload commits,
  which counts as activity).
