import json
import os
import time

import config
from . import clock
from .http import session

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


_last_call = [0.0]
_gone = set()          # model names Google says don't exist (skipped for the rest of the run)
MIN_GAP = 6            # seconds between requests, to stay under the free tier's per-minute limits


def _post(model, body, key):
    wait = MIN_GAP - (time.time() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.time()
    return session.post(API.format(model=model), json=body, headers={"x-goog-api-key": key}, timeout=300)


def ask_json(prompt, temperature=0.9, patient=True):
    """Send a prompt to Gemini and return parsed JSON.
    Patient with the free tier: paces requests, backs off when Google is busy (429/503),
    falls back to the next model, and goes round the whole list again before giving up."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY is not set. See README, step 2.")
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
    }
    last_err = None
    rounds, attempts, cap = (3, 5, 150) if patient else (1, 2, 45)
    for round_ in range(rounds):
        for model in config.GEMINI_MODELS:
            if model in _gone:
                continue
            for attempt in range(attempts):
                clock.check(300)  # a slow Gemini answer can take up to 5 minutes
                try:
                    r = _post(model, body, key)
                except Exception as e:  # timeout or dropped connection
                    last_err = f"{model}: {type(e).__name__}"
                    print(f"  ! Gemini {last_err}, retrying…")
                    time.sleep(20 * (attempt + 1))
                    continue
                if r.status_code == 404:
                    last_err = f"model {model} not found"
                    print(f"  ! {last_err}, skipping it")
                    _gone.add(model)
                    break
                if r.status_code in (429, 500, 502, 503, 504):
                    last_err = f"{model}: {r.status_code}"
                    pause = min(cap, 30 * (attempt + 1))
                    print(f"  ! Gemini busy ({r.status_code}) on {model}, waiting {pause}s…")
                    time.sleep(pause)
                    continue
                if r.status_code != 200:
                    last_err = f"{model}: {r.status_code} {r.text[:300]}"
                    print(f"  ! Gemini error {last_err}")
                    break
                try:
                    text = r.json()["candidates"][0]["content"]["parts"][-1]["text"]
                    return json.loads(_strip_fences(text))
                except Exception as e:  # malformed answer — retry
                    last_err = f"{model}: bad JSON ({e})"
                    continue
        if all(m in _gone for m in config.GEMINI_MODELS):
            break
        if round_ < rounds - 1:
            clock.check(600)
            print("  ! All Gemini models busy — waiting 3 minutes, then trying again…")
            time.sleep(180)
    raise RuntimeError(f"Gemini failed: {last_err}")


def _strip_fences(t):
    t = t.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1].rsplit("```", 1)[0]
    return t
