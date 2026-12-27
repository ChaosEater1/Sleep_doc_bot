"""
One place that talks to the AI writers.

Order: set by PREFER. "claude" (Saturday documentary): Claude first, Gemini as backup.
"gemini" (daily Shorts, see config.SHORTS_AI_FIRST): Gemini first, Claude only if Gemini fails.
"gemini_only" (Tue/Thu documentaries): Gemini, never Claude.

If no AI gives a usable answer (errors, timeouts, garbled replies, out of run time), ask_json raises
AIUnavailable. That is NOT a verdict on the topic: callers must keep the topic in the pool.
  - role="write": scripts, plans, topics  -> config.CLAUDE_WRITE_MODEL (Haiku: cheap, fast)
  - role="check": fact-checking           -> config.CLAUDE_CHECK_MODEL (Sonnet: careful)
"""
import json
import os
import time

import config
from . import clock, gemini


class AIUnavailable(RuntimeError):
    """The AI couldn't give a usable answer. Not the topic's fault: keep it in the pool."""
from .http import session

API = "https://api.anthropic.com/v1/messages"
SYSTEM = ("You are part of an automated pipeline. Reply with ONE valid JSON object only, exactly in the "
          "format the user asks for: no prose, no markdown fences, nothing before or after the JSON.")


def _extract_json(text):
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1].rsplit("```", 1)[0]
    a, b = t.find("{"), t.rfind("}")
    return json.loads(t[a:b + 1] if a != -1 and b != -1 else t)


def _claude(prompt, temperature, model):
    key = os.environ["ANTHROPIC_API_KEY"]
    body = {"model": model, "max_tokens": config.CLAUDE_MAX_TOKENS, "temperature": min(1.0, temperature),
            "system": SYSTEM, "messages": [{"role": "user", "content": prompt}]}
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    last = None
    for attempt in range(6):
        try:
            r = session.post(API, json=body, headers=headers, timeout=300)
        except Exception as e:
            last = f"{type(e).__name__}"
            print(f"  ! Claude {model}: {last}, retrying…")
            time.sleep(15 * (attempt + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504, 529):
            last = f"{r.status_code}"
            wait = int(r.headers.get("retry-after", 0) or 0) or 20 * (attempt + 1)
            print(f"  ! Claude {model} busy ({r.status_code}), waiting {wait}s…")
            time.sleep(min(wait, 120))
            continue
        if r.status_code == 400 and "temperature" in r.text and "temperature" in body:
            body.pop("temperature")  # some models don't accept it: retry without
            continue
        if r.status_code != 200:
            raise RuntimeError(f"Claude {model} error {r.status_code}: {r.text[:300]}")
        data = r.json()
        text = "".join(part.get("text", "") for part in data.get("content", []) if part.get("type") == "text")
        try:
            return _extract_json(text)
        except Exception as e:
            last = f"bad JSON ({e})"
            print(f"  ! Claude {model} gave {last}, retrying…")
            if data.get("stop_reason") == "max_tokens":
                body["max_tokens"] = min(32000, body["max_tokens"] * 2)
            continue
    raise RuntimeError(f"Claude {model} failed: {last}")


PREFER = "claude"


def _claude_ok():
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and config.USE_CLAUDE


def ask_json(prompt, temperature=0.9, role="write"):
    try:
        out = _route(prompt, temperature, role)
    except SystemExit:
        raise
    except clock.OutOfTime as e:
        raise AIUnavailable(str(e)) from e
    except AIUnavailable:
        raise
    except Exception as e:
        raise AIUnavailable(f"{type(e).__name__}: {e}") from e
    if not isinstance(out, dict):
        raise AIUnavailable("garbled reply (not a JSON object)")
    return out


def need(reply, *keys):
    """Raise AIUnavailable if a reply is missing keys it must have: a garbled answer, not a verdict."""
    missing = [k for k in keys if k not in reply]
    if missing:
        raise AIUnavailable(f"garbled reply (missing {', '.join(missing)})")
    return reply


def _route(prompt, temperature, role):
    clock.check(120)
    model = config.CLAUDE_CHECK_MODEL if role == "check" else config.CLAUDE_WRITE_MODEL
    if PREFER == "gemini_only":
        return gemini.ask_json(prompt, temperature, patient=True)
    if PREFER == "gemini" and os.environ.get("GEMINI_API_KEY"):
        if not _claude_ok():
            return gemini.ask_json(prompt, temperature)
        try:  # patient: Gemini gets its full retries and waits before Claude steps in
            return gemini.ask_json(prompt, temperature, patient=True)
        except clock.OutOfTime:
            raise
        except Exception as e:
            print(f"  ! Gemini failed ({e}) — Claude is taking over for this step")
        return _claude(prompt, temperature, model)
    if _claude_ok():
        try:
            return _claude(prompt, temperature, model)
        except Exception as e:
            if not os.environ.get("GEMINI_API_KEY"):
                raise
            print(f"  ! Claude unavailable ({e}) — using free Gemini as backup")
    return gemini.ask_json(prompt, temperature)
