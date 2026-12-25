"""Voice-over for a daily video: build/<id>/story.json -> voice.wav and timeline.json. Exits with 1 when no take is good enough.

The lines are read together, a few sentences in one breath, because lines read one by one are what makes a voice sound like a machine.
Each part of a video has its own tone (voice/host.json). A take that is too quick is slowed down, and every full stop gets a real pause.
Whisper then writes down what it hears. A take counts only if every number is heard exactly as written and nearly all words are there.

    MODELS=models python video/daily/voice.py <id>       (MODELS holds VoxCPM2/ and whisper/)
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch

if not hasattr(torch.jit, "script"):                 # voxcpm still asks for it, newer torch dropped it
    torch.jit.script = lambda f=None, *a, **k: f
from faster_whisper import WhisperModel               # noqa: E402
from voxcpm import VoxCPM                             # noqa: E402

from words import Word, joined, judge, spoken, stops, tokens             # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("MODELS", "models"))
HOST = json.loads((ROOT / "voice/host.json").read_text())          # {"file", "style", "tone"}: who speaks, how, and what changes from part to part
TAKES, GOOD, FLOOR, STEPS = 4, .89, .85, 10
LEAD, GAP, BREATH = .12, .2, 105                      # seconds before the first word and between breaths; letters in one breath
PACE, SLOWEST = 17.5, .85                            # letters a second while speaking: about 140 spoken words a minute once the pauses are in; how far a take may be slowed down
PART = {"hook": "hook", "ask": "end", "cta": "end"}


def breaths(beats: list[dict]) -> list[list[dict]]:
    out: list[list[dict]] = [[]]
    for b in beats:
        if out[-1] and (out[-1][-1].get("gap") or PART.get(out[-1][-1]["id"]) != PART.get(b["id"]) or sum(len(x["text"]) for x in out[-1]) + len(b["text"]) > BREATH):
            out.append([])
        out[-1].append(b)
    return out


def trim(w: np.ndarray, sr: int) -> np.ndarray:
    loud = np.flatnonzero(np.abs(w) > .012)
    return w[max(0, loud[0] - int(.03 * sr)): loud[-1] + int(.1 * sr)] if len(loud) else w


def slower(w: np.ndarray, sr: int, by: float) -> np.ndarray:
    """Stretches speech without changing its pitch."""
    with tempfile.TemporaryDirectory() as d:
        sf.write(f"{d}/a.wav", w, sr, subtype="FLOAT")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{d}/a.wav", "-af", f"rubberband=tempo={by:.3f}:transients=smooth:formant=preserved:pitchq=quality:window=long", "-c:a", "pcm_f32le", f"{d}/b.wav"], check=True)
        return sf.read(f"{d}/b.wav", dtype="float32")[0]


def rest(w: np.ndarray, sr: int, heard: list[Word], wanted: list[tuple[int, float]]) -> tuple[np.ndarray, list[Word]]:
    """Makes the pauses after the given words at least as long as wanted. Cuts only where it is quietest, so no sound is clipped."""
    hop, pieces, words, last, shift = sr // 200, [], list(heard), 0, 0.0
    level = np.array([np.sqrt(np.mean(w[i:i + 2 * hop] ** 2)) for i in range(0, len(w), hop)])
    for k, want in wanted:
        a, b = int((heard[k].end - .12) * 200), int((heard[k + 1].start + .12) * 200)
        a, b = max(a, int(heard[k].start * 200) + 6), min(b, int(heard[k + 1].end * 200) - 6, len(level) - 1)
        if b <= a:
            continue
        m = a + int(np.argmin(level[a:b])); lo = hi = m
        while lo > 0 and level[lo - 1] < .012:
            lo -= 1
        while hi < len(level) - 1 and level[hi + 1] < .012:
            hi += 1
        add, at = want - (hi - lo) / 200, m * hop
        if add < .03 or at <= last:
            continue
        n, piece = int(.008 * sr), w[last:at].copy()
        piece[-n:] *= np.linspace(1, 0, n)
        w[at:at + n] *= np.linspace(0, 1, n)
        pieces += [piece, np.zeros(int(add * sr), np.float32)]
        shift += int(add * sr) / sr; last = at
        words[k] = words[k]._replace(end=min(words[k].end, at / sr + shift - add))
        words[k + 1:] = [Word(x.word, max(x.start, at / sr) + shift, x.end + shift) for x in heard[k + 1:]]
    return np.concatenate(pieces + [w[last:]]), words


def main(vid: str) -> None:
    torch.set_num_threads(os.cpu_count() or 4)
    out = ROOT / "build" / vid
    story = json.loads((out / "story.json").read_text())
    beats, names = story["beats"], {t for n in story["names"] for t in tokens(n)}
    tts = VoxCPM.from_pretrained(str(MODELS / "VoxCPM2"), load_denoiser=False, optimize=False)
    asr, sr = WhisperModel(str(MODELS / "whisper"), device="cpu", compute_type="int8"), tts.tts_model.sample_rate
    track, at, lines = [], LEAD, []
    for n, group in enumerate(breaths(beats)):
        say, rushed, best = " ".join(spoken(b.get("say", b["text"]), True) for b in group), False, (0.0, None, None, None, 0)
        for take in range(TAKES):
            torch.manual_seed(20 + 10 * n + take)
            text = say.replace(", ", "... ") if rushed else say       # dots make it linger where commas didn't
            wav = trim(np.asarray(tts.generate(text=f"({HOST['style']}, {HOST['tone'][PART.get(group[0]['id'], 'middle')]}){text}", reference_wav_path=str(ROOT / "voice" / HOST["file"]), cfg_value=2.0, inference_timesteps=STEPS), np.float32), sr)
            heard = joined(w for s in asr.transcribe(librosa.resample(wav, orig_sr=sr, target_sr=16000), word_timestamps=True, language="en")[0] for w in s.words)
            silent = sum(max(0, b.start - a.end) for a, b in zip(heard, heard[1:]))
            pace = len(say) / max(.1, len(wav) / sr - silent)         # letters a second while speaking; a stumble shows here
            score, cuts, note = judge(group, heard, names) if heard and 8 < pace < 24 else (0, None, f"pace {pace:.0f}")
            rushed = pace * SLOWEST > PACE + .5
            score -= max(0, pace * SLOWEST - PACE) * .03              # of two good takes, the calmer one wins
            print(f"{vid} breath {n + 1} take {take + 1}: {len(wav) / sr:.1f}s, pace {pace:.1f}, match {score:.2f} {note} | {' '.join(w.word.strip() for w in heard)}", flush=True)
            if score > best[0]:
                best = (score, wav, heard, cuts, pace)
            if score >= GOOD and not rushed:
                break
        score, wav, heard, cuts, pace = best
        if score < FLOOR:
            sys.exit(f"{vid}: no good take of breath {n + 1}, so no video")
        by = max(SLOWEST, min(1.0, PACE / pace))
        if by < .98:
            wav = slower(wav, sr, by); heard = [Word(x.word, x.start / by, x.end / by) for x in heard]
        wav, heard = rest(wav, sr, heard, stops(group, heard))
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
