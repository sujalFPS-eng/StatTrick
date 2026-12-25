"""Voice-over for a video: scripts/<id>.json -> build/<id>/voice.wav and timeline.json (when each line and word is said).

The narrator is one designed voice (voice/narrator.wav), copied by Qwen3-TTS so every video sounds like the same person.
Every line is transcribed again with Whisper; the take whose words match the script best is kept.

Usage: python lib/voice.py raphinha [pedri ...]      (MODELS points at the folder with Base/ and whisper/)
"""
import json, os, re, sys
from difflib import SequenceMatcher
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch
from faster_whisper import WhisperModel
from qwen_tts import Qwen3TTSModel

ROOT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("MODELS", "models"))
TAKES, GOOD = 3, 0.93
LEAD, GAP = 0.12, 0.16                     # seconds before the first word, and between lines
UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()


def spell(n: int) -> str:
    if n < 20: return UNITS[n]
    if n < 100: return TENS[n // 10] + (f" {UNITS[n % 10]}" if n % 10 else "")
    return f"{UNITS[n // 100]} hundred" + (f" and {spell(n % 100)}" if n % 100 else "")


def words(s: str) -> str:
    s = re.sub(r"(\d+)(st|nd|rd|th)?", lambda m: f" {spell(int(m[1]))} " if int(m[1]) < 1000 else m[0], s.lower()).replace("-", " ")
    return " ".join(re.sub(r"[^\w\s]", "", s).split())


def trim(w: np.ndarray, sr: int) -> np.ndarray:
    loud = np.flatnonzero(np.abs(w) > 0.012)
    return w[max(0, loud[0] - int(.02 * sr)): loud[-1] + int(.09 * sr)] if len(loud) else w


def main(ids: list[str]) -> None:
    torch.set_num_threads(os.cpu_count() or 4)
    tts = Qwen3TTSModel.from_pretrained(str(MODELS / "Base"), device_map="cpu", dtype=torch.float32)
    asr = WhisperModel(str(MODELS / "whisper"), device="cpu", compute_type="int8")
    ref = json.loads((ROOT / "voice/narrator.json").read_text())
    prompt = tts.create_voice_clone_prompt(ref_audio=str(ROOT / "voice/narrator.wav"), ref_text=ref["text"])
    for vid in ids:
        script = json.loads((ROOT / f"scripts/{vid}.json").read_text())
        out = ROOT / "build" / vid
        out.mkdir(parents=True, exist_ok=True)
        track, at, lines, sr = [], LEAD, [], 24000
        for b in script["beats"]:
            say, best = b.get("say", b["text"]), (-1.0, None, None, "")
            for take in range(TAKES):
                torch.manual_seed(11 + take)
                wav, sr = tts.generate_voice_clone(text=say, language="English", voice_clone_prompt=prompt)
                w = trim(np.asarray(wav[0], dtype=np.float32), sr)
                heard = [x for s in asr.transcribe(librosa.resample(w, orig_sr=sr, target_sr=16000), word_timestamps=True, language="en")[0] for x in s.words]
                text = " ".join(x.word.strip() for x in heard)
                score = SequenceMatcher(None, words(say), words(text)).ratio()
                if score > best[0]: best = (score, w, heard, text)
                if score >= GOOD: break
            score, w, heard, text = best
            print(f"{vid}/{b['id']}: {len(w) / sr:.1f}s match {score:.2f} | {text}", flush=True)
            lines.append({"id": b["id"], "text": b["text"], "start": round(at, 3), "end": round(at + len(w) / sr, 3), "match": round(score, 3),
                          "words": [[x.word.strip(), round(at + x.start, 3), round(at + x.end, 3)] for x in heard]})
            track.append((at, w))
            at += len(w) / sr + b.get("gap", GAP)
        full = np.zeros(int((at + 1) * sr), np.float32)
        for t, w in track: full[int(t * sr): int(t * sr) + len(w)] += w
        sf.write(out / "voice.wav", full, sr)
        (out / "timeline.json").write_text(json.dumps({"id": vid, "end": round(at, 3), "lines": lines}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
