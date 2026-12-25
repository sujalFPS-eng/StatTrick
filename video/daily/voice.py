"""Voice-over for a daily video: build/<id>/story.json -> voice.wav and timeline.json. Exits with 1 when no take is good enough.

The lines are read together, a few sentences in one breath, because lines read one by one are what makes a voice sound like a machine.
Whisper then writes down what it hears. A take counts only if every number is heard exactly as written and nearly all words are there.

    MODELS=models python video/daily/voice.py <id>       (MODELS holds VoxCPM2/ and whisper/)
"""
import json
import os
import sys
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch

if not hasattr(torch.jit, "script"):                 # voxcpm still asks for it, newer torch dropped it
    torch.jit.script = lambda f=None, *a, **k: f
from faster_whisper import WhisperModel               # noqa: E402
from voxcpm import VoxCPM                             # noqa: E402

from words import joined, judge, spoken, tokens             # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("MODELS", "models"))
HOST = json.loads((ROOT / "voice/host.json").read_text())          # {"file", "style"}: who speaks, and how
TAKES, GOOD, FLOOR, STEPS = 3, .93, .85, 10
LEAD, GAP, BREATH = .12, .14, 230                     # seconds before the first word and between breaths; letters in one breath


def breaths(beats: list[dict]) -> list[list[dict]]:
    out: list[list[dict]] = [[]]
    for b in beats:
        if out[-1] and (out[-1][-1].get("gap") or sum(len(x["text"]) for x in out[-1]) + len(b["text"]) > BREATH):
            out.append([])
        out[-1].append(b)
    return out


def trim(w: np.ndarray, sr: int) -> np.ndarray:
    loud = np.flatnonzero(np.abs(w) > .012)
    return w[max(0, loud[0] - int(.03 * sr)): loud[-1] + int(.1 * sr)] if len(loud) else w


def main(vid: str) -> None:
    torch.set_num_threads(os.cpu_count() or 4)
    out = ROOT / "build" / vid
    story = json.loads((out / "story.json").read_text())
    beats, names = story["beats"], {t for n in story["names"] for t in tokens(n)}
    tts = VoxCPM.from_pretrained(str(MODELS / "VoxCPM2"), load_denoiser=False, optimize=False)
    asr, sr = WhisperModel(str(MODELS / "whisper"), device="cpu", compute_type="int8"), tts.tts_model.sample_rate
    track, at, lines = [], LEAD, []
    for n, group in enumerate(breaths(beats)):
        say, best = " ".join(spoken(b.get("say", b["text"]), True) for b in group), (0.0, None, None, None)
        for take in range(TAKES):
            torch.manual_seed(20 + 10 * n + take)
            wav = trim(np.asarray(tts.generate(text=f"({HOST['style']}){say}", reference_wav_path=str(ROOT / "voice" / HOST["file"]), cfg_value=2.0, inference_timesteps=STEPS), np.float32), sr)
            heard = joined(w for s in asr.transcribe(librosa.resample(wav, orig_sr=sr, target_sr=16000), word_timestamps=True, language="en")[0] for w in s.words)
            pace = len(say) / (len(wav) / sr)         # letters a second; a stumble or an endless pause shows here
            score, cuts, note = judge(group, heard, names) if heard and 9 < pace < 24 else (0, None, f"pace {pace:.0f}")
            print(f"{vid} breath {n + 1} take {take + 1}: {len(wav) / sr:.1f}s, match {score:.2f} {note} | {' '.join(w.word.strip() for w in heard)}", flush=True)
            if score > best[0]:
                best = (score, wav, heard, cuts)
            if score >= GOOD:
                break
        score, wav, heard, cuts = best
        if score < FLOOR:
            sys.exit(f"{vid}: no good take of breath {n + 1}, so no video")
        for b, (i, j) in zip(group, cuts):
            ws = heard[i:j]
            lines.append({"id": b["id"], "text": b["text"], "start": round(at + ws[0].start, 3), "end": round(at + ws[-1].end, 3), "match": round(score, 3), "words": [[w.word.strip(), round(at + w.start, 3), round(at + w.end, 3)] for w in ws]})
        track.append((at, wav))
        at += len(wav) / sr + group[-1].get("gap", GAP)
    full = np.zeros(int((at + 1) * sr), np.float32)
    for t, w in track:
        full[int(t * sr): int(t * sr) + len(w)] += w
    sf.write(out / "voice.wav", full, sr)
    (out / "timeline.json").write_text(json.dumps({"id": vid, "end": round(at, 3), "lines": lines}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
