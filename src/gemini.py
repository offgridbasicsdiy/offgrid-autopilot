"""Tiny Gemini API client (REST, free tier friendly): retries with backoff, model fallback, JSON parsing.

Only a handful of calls are made per video (research + script, sometimes one repair), so the
low free-tier daily limits (~20 requests/day on Flash models) are enough for 3 videos a week.
"""
import datetime
import json
import os
import re
import time

import requests

from .config import log

API = "https://generativelanguage.googleapis.com/v1beta"


class GeminiError(RuntimeError):
    pass


class Gemini:
    def __init__(self, api_key=None, max_retries=4, temperature=0.7, session=None, usage=None, daily_cap=None):
        """usage: dict {date: requests} kept in published.json, shared by both products (long videos + Shorts);
        daily_cap: stop before sending more than this many requests on one Google day (midnight Pacific reset)."""
        self.usage = usage if usage is not None else {}
        self.daily_cap = daily_cap
        self.key = api_key or os.environ.get("GEMINI_API_KEY", "")
        if not self.key:
            raise GeminiError("GEMINI_API_KEY is not set")
        self.max_retries = max_retries
        self.temperature = temperature
        self.s = session or requests.Session()
        self.calls = 0
        self._available = None

    # ---- model discovery (used when a configured model name no longer exists) ----
    def available_models(self):
        if self._available is None:
            try:
                r = self.s.get(f"{API}/models", params={"key": self.key, "pageSize": 200}, timeout=30)
                r.raise_for_status()
                self._available = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                                   if "generateContent" in m.get("supportedGenerationMethods", [])]
            except Exception as e:  # noqa
                log.warning("could not list Gemini models: %s", e)
                self._available = []
        return self._available

    def generate(self, prompt, models, json_mode=False, search=False, system=None, max_tokens=16384):
        """Return (text, model_used, grounding_metadata). Tries each model; on 404 adds auto-discovered Flash models."""
        tried, queue, last = set(), list(models), None
        discovered = False
        while queue:
            model = queue.pop(0)
            if model in tried:
                continue
            tried.add(model)
            try:
                text, meta = self._call(model, prompt, json_mode, search, system, max_tokens)
                return text, model, meta
            except GeminiError as e:
                last = e
                msg = str(e)
                log.warning("gemini %s failed: %s", model, msg[:200])
                if ("404" in msg or "not found" in msg.lower()) and not discovered:
                    discovered = True
                    extra = [m for m in self.available_models() if re.search(r"flash|gemma", m) and "image" not in m
                             and "tts" not in m and "live" not in m and "audio" not in m and "embedding" not in m]
                    extra.sort(key=lambda m: ("lite" in m, "gemma" in m, "preview" in m or "exp" in m))
                    queue.extend(extra[:6])
        raise GeminiError(f"all models failed; last error: {last}")

    def _call(self, model, prompt, json_mode, search, system, max_tokens):
        is_gemma = model.startswith("gemma")
        body = {"contents": [{"role": "user", "parts": [{"text": (system + "\n\n" + prompt) if (system and is_gemma) else prompt}]}],
                "generationConfig": {"temperature": self.temperature, "maxOutputTokens": max_tokens}}
        if system and not is_gemma:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if json_mode and not search and not is_gemma:
            body["generationConfig"]["responseMimeType"] = "application/json"
        if search:
            body["tools"] = [{"google_search": {}}]
        url = f"{API}/models/{model}:generateContent"
        delay = 8
        for attempt in range(self.max_retries + 1):
            today = google_day()
            if self.daily_cap and self.usage.get(today, 0) >= self.daily_cap:
                raise GeminiError(f"local daily budget of {self.daily_cap} Gemini requests reached for {today} (config gemini.daily_request_cap)")
            self.calls += 1
            self.usage[today] = self.usage.get(today, 0) + 1
            try:
                r = self.s.post(url, params={"key": self.key}, json=body, timeout=240)
            except requests.RequestException as e:
                if attempt == self.max_retries:
                    raise GeminiError(f"network: {e}")
                time.sleep(delay); delay *= 2; continue
            if r.status_code == 200:
                data = r.json()
                cands = data.get("candidates") or []
                if not cands:
                    raise GeminiError(f"no candidates (blocked?): {json.dumps(data)[:300]}")
                parts = cands[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                if not text.strip():
                    raise GeminiError(f"empty response, finishReason={cands[0].get('finishReason')}")
                return text, cands[0].get("groundingMetadata") or {}
            if r.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                wait = delay
                m = re.search(r'"retryDelay":\s*"(\d+)', r.text)
                if m:
                    wait = max(wait, int(m.group(1)) + 1)
                if r.status_code == 429 and search and "billing" in r.text.lower():
                    raise GeminiError(f"429 Search grounding is not on the free tier for {model}")
                if r.status_code == 429 and ("PerDay" in r.text or "per day" in r.text.lower() or "billing" in r.text.lower()):
                    raise GeminiError(f"429 daily quota reached for {model}")
                log.info("gemini %s HTTP %s, retrying in %ss", model, r.status_code, wait)
                time.sleep(min(wait, 90)); delay *= 2; continue
            raise GeminiError(f"HTTP {r.status_code}: {r.text[:400]}")
        raise GeminiError("retries exhausted")


def google_day(now=None):
    """Free-tier daily limits reset at midnight Pacific time."""
    try:
        from zoneinfo import ZoneInfo
        now = now or datetime.datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:  # noqa
        now = now or (datetime.datetime.utcnow() - datetime.timedelta(hours=8))
    return now.strftime("%Y-%m-%d")


def prune_usage(usage, keep_days=21):
    for d in sorted(usage)[:-keep_days]:
        usage.pop(d, None)
    return usage


def parse_json(text):
    """Parse JSON from a model reply (tolerates ```json fences and leading prose)."""
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    start = min([i for i in (t.find("{"), t.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise ValueError("no JSON found in model reply")
    opener = t[start]; closer = "}" if opener == "{" else "]"
    end = t.rfind(closer)
    cand = t[start:end + 1]
    cand = re.sub(r",\s*([}\]])", r"\1", cand)  # trailing commas
    return json.loads(cand)
