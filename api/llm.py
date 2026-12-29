"""Optional Gemini calls (the same GEMINI_API_KEY the Streamlit app uses for tactical briefs).

Everything that uses this has a no-key path, so the API runs fine without it, and when the free limit is reached.
The model must be one with a free tier, and the key must come from a Google project without billing: StatTrick
must never cost anything. Model output is
always treated as untrusted text: callers validate it against known players and columns, and
never execute it or put it in SQL.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import defaultdict

from api import guard

# Both on Google's free tier, asked in this order. The light one is quick and plenty for what we ask; the larger one
# is often too busy to answer free requests (504 after a minute, Dec 2026), so it only steps in.
MODELS = ("gemini-3.5-flash-lite", "gemini-3.8-flash")
PER_DAY = int(os.getenv("GEMINI_PER_DAY", "300"))          # calls a day for all visitors together, so nobody can run up a bill
TIMEOUT_MS = 10_000                 # per model; Google takes no less than this
PAUSE_S = 15 * 60                   # Google said its free limit is reached: don't ask again for this long
_failing: dict[str, guard.Breaker] = defaultdict(lambda: guard.Breaker(fails=3, rest=5 * 60))          # by model: each failure costs a visitor up to TIMEOUT_MS
log = logging.getLogger("uvicorn.error")
_lock = threading.Lock()
_used = {"day": 0, "calls": 0}
_paused_until: dict[str, float] = {}           # by model: each has its own free limit


def _count() -> None:
    with _lock:
        today = int(time.time() // 86400)
        if _used["day"] != today:
            _used.update(day=today, calls=0)
        if _used["calls"] >= PER_DAY:
            raise RuntimeError("Today's Gemini calls are used up")
        _used["calls"] += 1


def available() -> bool:
    return bool(os.getenv("GEMINI_API_KEY"))


def generate(prompt: str, as_json: bool = False, timeout_ms: int = TIMEOUT_MS) -> str:
    from google import genai             # imported lazily: only needed when a key is set
    from google.genai import errors
    key = os.environ["GEMINI_API_KEY"].strip()
    client = genai.Client(api_key=key, http_options={"timeout": timeout_ms})
    # Google asks for no temperature from Gemini 3.6 on; "low" is the least thinking both models can do
    config = {"thinking_config": {"thinking_level": "low"}}
    if as_json:
        config["response_mime_type"] = "application/json"
    failed: Exception = RuntimeError("Gemini isn't asked right now: its free limit is reached or it keeps failing")
    for model in MODELS:
        if time.time() < _paused_until.get(model, 0):
            continue
        if not _failing[model].closed():
            continue
        _count()
        try:
            text = client.models.generate_content(model=model, contents=prompt, config=config).text or ""
            _failing[model].worked()
            return text
        except Exception as e:                                                      # noqa: BLE001
            # the reason goes to the log only, without the key, which Google repeats in some of its messages
            log.warning("Gemini call failed: %s: %s: %s", model, type(e).__name__, str(e).replace(key, "[key]")[:400])
            _failing[model].failed()
            if isinstance(e, errors.APIError) and e.code == 429:
                _paused_until[model] = time.time() + PAUSE_S
            failed = e
    raise failed


def generate_json(prompt: str, timeout_ms: int = TIMEOUT_MS) -> dict:
    text = generate(prompt, as_json=True, timeout_ms=timeout_ms).strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    out = json.loads(text)
    return out if isinstance(out, dict) else {}
