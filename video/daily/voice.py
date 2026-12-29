"""Voice-over for a daily video: build/<id>/story.json -> voice.wav and timeline.json. Exits with 1 when no take is good enough.

The whole script is one take: one voice, one mood, its own pauses. Nothing is stretched, joined or recorded in parts, because that is what
made earlier voices sound broken. Only a quiz question gets extra silence after it, for the countdown.
Whisper then writes down what it hears. A take counts only if every number is heard exactly as written and nearly all words are there.

    MODELS=models python video/daily/voice.py <id>       (MODELS holds voice/ and whisper/)
"""
import json
import os
import sys
import time
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch
from faster_whisper import WhisperModel
from qwen_tts import Qwen3TTSModel

from words import joined, judge, spoken, tokens

ROOT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("MODELS", "models"))
HOST = json.loads((ROOT / "voice/host.json").read_text())          # {"speaker", "style"}: who speaks, and how
TAKES, GOOD, FLOOR = 6, .93, .86
PACE, PAUSE, LEAD = (100, 185), 1.8, .12              # words a minute; the longest silence a take may have; seconds before the first word


def trim(w: np.ndarray, sr: int) -> np.ndarray:
    loud = np.flatnonzero(np.abs(w) > .012)
    return w[max(0, loud[0] - int(.03 * sr)): loud[-1] + int(.15 * sr)] if len(loud) else w


def quietest(w: np.ndarray, sr: int, a: float, b: float) -> int:
    """The sample between two moments where nothing is being said."""
    n, lo, hi = int(.02 * sr), int(a * sr), max(int(b * sr), int(a * sr) + int(.06 * sr))
    level = np.convolve(w[lo:hi + n] ** 2, np.ones(n) / n, "valid")
    return lo + int(np.argmin(level)) + n // 2


def main(vid: str) -> None:
    torch.set_num_threads(os.cpu_count() or 4)
    out = ROOT / "build" / vid
    story = json.loads((out / "story.json").read_text())
    beats, names = story["beats"], {t for n in story["names"] for t in tokens(n)}
    cpu = Path("/proc/cpuinfo")
    half = cpu.exists() and "_bf16" in cpu.read_text()          # without that instruction bfloat16 is ten times slower than float32
    tts = Qwen3TTSModel.from_pretrained(str(MODELS / "voice"), device_map="cpu", dtype=torch.bfloat16 if half else torch.float32)
    asr = WhisperModel(str(MODELS / "whisper"), device="cpu", compute_type="int8")
    say, best = " ".join(spoken(b.get("say", b["text"]), True) for b in beats), (0.0, None, None, None)
    for take in range(TAKES):
        torch.manual_seed(7 + take); began = time.time()
        wavs, sr = tts.generate_custom_voice(text=say, language="English", speaker=HOST["speaker"], instruct=HOST["style"],
                                               max_new_tokens=int(len(say.split()) / PACE[0] * 60 * 12.5))         # 12.5 a second: a take that would be too slow stops early
        wav = trim(np.asarray(wavs[0], np.float32), sr)
        pace, score, sound = len(say.split()) / (len(wav) / sr) * 60, 0, librosa.resample(wav, orig_sr=sr, target_sr=16000)
        for wait in (0, 7, 13):          # Whisper listens in 30 second windows and can hear a word on the edge twice ("26, 6"), so a take that fails is heard again with other edges
            got = joined(w for s in asr.transcribe(np.concatenate([np.zeros(wait * 16000, np.float32), sound]), word_timestamps=True, language="en", condition_on_previous_text=False)[0] for w in s.words)
            got = [w._replace(start=max(0, w.start - wait), end=max(0, w.end - wait)) for w in got]
            rest_ = max((b.start - a.end for a, b in zip(got, [*got[1:], got[-1]._replace(start=len(wav) / sr)])), default=9) if got else 9      # speech Whisper skipped counts as a pause
            now = judge(beats, got, names) if got and PACE[0] < pace < PACE[1] and rest_ < PAUSE else (0, None, "wrong pace")
            if not wait or now[0] > score:
                (score, cuts, note), heard, rest = now, got, rest_
            if score >= GOOD or not PACE[0] < pace < PACE[1]:
                break
        print(f"{vid} take {take + 1}: {len(wav) / sr:.1f}s made in {time.time() - began:.0f}s, {pace:.0f} words a minute, longest pause {rest:.2f}s, match {score:.2f} {note} | {' '.join(w.word.strip() for w in heard)}", flush=True)
        if score and heard and "app" not in tokens(heard[-1].word)[-1:]:       # stopped before the end of the address
            score = 0
        if score > best[0]:
            best = (score, wav, heard, cuts)
        if score >= GOOD:
            break
    score, wav, heard, cuts = best
    if score < FLOOR:
        sys.exit(f"{vid}: no good take, so no video")
    lines, parts, at, done = [], [np.zeros(int(LEAD * sr), np.float32)], LEAD, 0          # at: how much later a word sounds in the finished track
    for b, (i, j) in zip(beats, cuts):
        ws = heard[i:j]
        lines.append({"id": b["id"], "text": b["text"], "start": round(at + ws[0].start, 3), "end": round(at + ws[-1].end, 3), "match": round(score, 3), "words": [[w.word.strip(), round(at + w.start, 3), round(at + w.end, 3)] for w in ws]})
        if b.get("gap") and j < len(heard):           # time to answer
            cut, more = quietest(wav, sr, ws[-1].end, heard[j].start), max(0, b["gap"] - (heard[j].start - ws[-1].end))
            parts += [wav[done:cut], np.zeros(int(more * sr), np.float32)]
            at, done = at + int(more * sr) / sr, cut
    full = np.concatenate([*parts, wav[done:], np.zeros(sr, np.float32)])
    sf.write(out / "voice.wav", full, sr)
    (out / "timeline.json").write_text(json.dumps({"id": vid, "end": round(len(full) / sr - .9, 3), "lines": lines}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
