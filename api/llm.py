"""Optional Gemini calls (the same GEMINI_API_KEY the Streamlit app uses for tactical briefs).

Everything that uses this has a no-key path, so the API runs fine without it, and when the free limit is reached.
The model must be one with a free tier, and the key must come from a Google project without billing: StatTrick
must never cost anything. Model output is
always treated as untrusted text: callers validate it against known players and columns, and
never execute it or put it in SQL.
"""
from __future__ import annotations

import json
import os
import threading
import time

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")          # free tier
PER_DAY = int(os.getenv("GEMINI_PER_DAY", "300"))          # calls a day for all visitors together, so nobody can run up a bill
TIMEOUT_MS = 20_000                 # nobody waits longer than this for an answer the rules can do without
PAUSE_S = 15 * 60                   # Google said its free limit is reached: don't ask again for this long
_lock = threading.Lock()
_used = {"day": 0, "calls": 0, "paused_until": 0.0}


def _count() -> None:
    with _lock:
        today = int(time.time() // 86400)
        if _used["day"] != today:
            _used.update(day=today, calls=0)
        if time.time() < _used.get("paused_until", 0):
            raise RuntimeError("Gemini's free limit is reached for now")
        if _used["calls"] >= PER_DAY:
            raise RuntimeError("Today's Gemini calls are used up")
        _used["calls"] += 1


def available() -> bool:
    return bool(os.getenv("GEMINI_API_KEY"))


def generate(prompt: str, as_json: bool = False, temperature: float = 0.0) -> str:
    _count()
    from google import genai             # imported lazily: only needed when a key is set
    from google.genai import errors
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={"timeout": TIMEOUT_MS})
    config = {"temperature": temperature}
    if as_json:
        config["response_mime_type"] = "application/json"
    try:
        return client.models.generate_content(model=MODEL, contents=prompt, config=config).text or ""
    except errors.APIError as e:
        if e.code == 429:
            _used["paused_until"] = time.time() + PAUSE_S
        raise


def generate_json(prompt: str) -> dict:
    text = generate(prompt, as_json=True).strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    out = json.loads(text)
    return out if isinstance(out, dict) else {}
