"""Step 3: narration audio per scene. edge-tts (free Microsoft neural voices) with word timings;
if edge-tts fails, the WHOLE episode is re-voiced with Piper (free, offline) so the voice never changes mid-video."""
import asyncio
import json
import os
import subprocess
import urllib.request
import wave

from .config import ffprobe_duration, log

PIPER_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US"


async def _edge_one(text, voice, rate, out_mp3, out_words):
    import edge_tts
    words = []
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:  # older edge-tts
        comm = edge_tts.Communicate(text, voice, rate=rate)
    with open(out_mp3 + ".tmp", "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append([chunk["text"], chunk["offset"] / 1e7, chunk["duration"] / 1e7])
    os.replace(out_mp3 + ".tmp", out_mp3)
    with open(out_words, "w") as f:
        json.dump(words, f)


async def _edge_all(scenes, adir, voice, rate, force):
    sem = asyncio.Semaphore(3)

    async def one(i, sc):
        mp3, wj = os.path.join(adir, f"scene{i:02d}.mp3"), os.path.join(adir, f"scene{i:02d}.words.json")
        if not force and os.path.exists(mp3) and ffprobe_duration(mp3) > 1:
            return
        async with sem:
            last = None
            for attempt in range(6):
                try:
                    await _edge_one(sc["narration"], voice, rate, mp3, wj)
                    if ffprobe_duration(mp3) > 1:
                        return
                    last = "empty audio"
                except Exception as e:  # noqa
                    last = e
                await asyncio.sleep(3 + 3 * attempt)
            raise RuntimeError(f"edge-tts failed for scene {i}: {last}")

    await asyncio.gather(*[one(i, sc) for i, sc in enumerate(scenes, 1)])


def _piper_model(name, cache):
    os.makedirs(cache, exist_ok=True)
    onnx = os.path.join(cache, name + ".onnx")
    if not os.path.exists(onnx):
        speaker, quality = name.split("-")[1], name.split("-")[2]
        for ext in (".onnx", ".onnx.json"):
            url = f"{PIPER_BASE}/{speaker}/{quality}/{name}{ext}"
            log.info("downloading Piper voice %s", url)
            urllib.request.urlretrieve(url, os.path.join(cache, name + ext))
    return onnx


def _piper_all(scenes, adir, name, cache):
    from piper import PiperVoice  # pip install piper-tts
    voice = PiperVoice.load(_piper_model(name, cache))
    for i, sc in enumerate(scenes, 1):
        wav = os.path.join(adir, f"scene{i:02d}.wav")
        with wave.open(wav, "wb") as wf:
            if hasattr(voice, "synthesize_wav"):
                voice.synthesize_wav(sc["narration"], wf)
            else:
                voice.synthesize(sc["narration"], wf)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav, "-ar", "24000", "-b:a", "64k",
                        os.path.join(adir, f"scene{i:02d}.mp3")], check=True)
        os.remove(wav)
        wj = os.path.join(adir, f"scene{i:02d}.words.json")
        if os.path.exists(wj):
            os.remove(wj)


def synthesize(script, adir, cfg, force=False):
    """Creates adir/sceneNN.mp3 (+ .words.json with edge-tts). Returns engine name."""
    os.makedirs(adir, exist_ok=True)
    v = cfg["voice"]
    marker = os.path.join(adir, "engine.txt")
    if os.path.exists(marker) and not force:
        eng = open(marker).read().strip()
        if all(ffprobe_duration(os.path.join(adir, f"scene{i:02d}.mp3")) > 1 for i in range(1, len(script["scenes"]) + 1)):
            return eng
    try:
        asyncio.run(_edge_all(script["scenes"], adir, v["edge_voice"], v.get("edge_rate", "+0%"), force))
        eng = "edge-tts " + v["edge_voice"]
    except Exception as e:  # noqa
        log.warning("edge-tts failed (%s); switching the whole episode to Piper", str(e)[:200])
        _piper_all(script["scenes"], adir, v.get("piper_voice", "en_US-lessac-medium"),
                   os.path.join(os.path.expanduser("~"), ".cache", "piper"))
        eng = "piper " + v.get("piper_voice", "en_US-lessac-medium")
    open(marker, "w").write(eng)
    return eng
