"""Voice-over for a daily video: build/<id>/story.json -> voice.wav and timeline.json. Exits with 1 when no take is good enough.

The lines are read together, a few sentences in one breath, because lines read one by one are what makes a voice sound like a machine.
Whisper then writes down what it hears. A take counts only if every number is heard exactly as written and nearly all words are there.

    MODELS=models python video/daily/voice.py <id>       (MODELS holds VoxCPM2/ and whisper/)
"""
import json
import os
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch

if not hasattr(torch.jit, "script"):                 # voxcpm still asks for it, newer torch dropped it
    torch.jit.script = lambda f=None, *a, **k: f
from faster_whisper import WhisperModel               # noqa: E402
from voxcpm import VoxCPM                             # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("MODELS", "models"))
HOST = json.loads((ROOT / "voice/host.json").read_text())          # {"file", "style"}: who speaks, and how
TAKES, GOOD, FLOOR, STEPS = 3, .93, .85, 10
LEAD, GAP, BREATH = .12, .14, 230                     # seconds before the first word and between breaths; letters in one breath
UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
SAME = {"nil": "zero", "gonna": "going", "kinda": "kind", "okay": "ok", "hes": "he", "its": "it", "versus": "against", "percent": ""}
SOUNDS = json.loads((ROOT / "voice/sounds.json").read_text())     # name -> how to say it, for names the voice gets wrong
ADDRESS = {"stat", "trick", "stattrick", "dot", "ver", "sell", "vercel", "app"}
NUMBERS = set(UNITS[2:] + TENS[2:] + ["zero", "hundred", "point"])


def spell(n: int) -> str:
    if n < 20:
        return UNITS[n]
    if n < 100:
        return TENS[n // 10] + (f" {UNITS[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{UNITS[n // 100]} hundred" + (f" and {spell(n % 100)}" if n % 100 else "")
    return str(n)


def spoken(s: str, aloud: bool = False) -> str:
    """Numbers written out, so the voice never has to guess how to read them. Aloud: hard names respelled too."""
    for name, sound in SOUNDS.items() if aloud else ():
        s = re.sub(rf"\b{name}\b", sound, s)
    s = re.sub(r"(\d+)\.(\d+)", lambda m: f"{spell(int(m[1]))} point {' '.join(UNITS[int(d)] for d in m[2])}", s)
    return re.sub(r"\d+", lambda m: spell(int(m[0])), s)


def tokens(s: str) -> list[str]:
    s = re.sub(r"(\d)\s?m\b", r"\1 million", s.lower().replace("€", " ").replace("$", " ").replace("£", " "))
    s = unicodedata.normalize("NFKD", spoken(s).replace("-", " ")).encode("ascii", "ignore").decode().replace("'", "")
    return [t for w in re.findall(r"[a-z]+", s) if (t := SAME.get(w, w)) and t not in ("euros", "euro", "and")]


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


def judge(group: list[dict], heard, names: set[str]) -> tuple[float, list[tuple[int, int]] | None, str]:
    """How well a take matches, and which heard words belong to each beat."""
    want = [(t, i) for i, b in enumerate(group) for t in tokens(b.get("say", b["text"]))]
    got = [(t, k) for k, w in enumerate(heard) for t in tokens(w.word)]
    # Whisper spells names and the web address its own way, so those words are matched when they can be but never counted
    sm = SequenceMatcher(None, [t for t, _ in want], [t for t, _ in got], autojunk=False)
    pair = {a + n: b + n for a, b, size in sm.get_matching_blocks() for n in range(size)}
    lost = [t for n, (t, _) in enumerate(want) if t in NUMBERS and n not in pair]
    extra = [t for n, (t, _) in enumerate(got) if t in NUMBERS and n not in set(pair.values())]
    cuts, start = [], 0
    for i in range(len(group)):
        mine = [pair[n] for n, (_, b) in enumerate(want) if b == i and n in pair]
        if not mine:
            return 0, None, f"{group[i]['id']} not heard"
        first = max(start, got[mine[0]][1] - next(n for n, x in enumerate([p for p, (_, b) in enumerate(want) if b == i]) if x in pair))
        cuts.append([first, got[mine[-1]][1] + 1])
        start = cuts[-1][1]
    for i in range(len(cuts) - 1):                    # words in between that nobody claimed end the earlier beat
        cuts[i][1] = cuts[i + 1][0] = max(cuts[i + 1][0], cuts[i][0] + 1)
    cuts[0][0], cuts[-1][1] = 0, len(heard)
    count = [n for n, (t, _) in enumerate(want) if t not in names and t not in ADDRESS]
    share = sum(n in pair for n in count) / max(len(count), 1) - .5 * max(0, len(got) - len(want) - 4) / len(want)
    free = [t for n, (t, _) in enumerate(got) if n not in set(pair.values())]
    near = [1 if n in pair else max((SequenceMatcher(None, t, g).ratio() for g in free), default=0) for n, (t, _) in enumerate(want) if t in names and t not in ADDRESS]
    share -= .1 * (1 - sum(near) / len(near)) if near else 0          # of two good takes, the one whose names sound closer wins
    return (0 if lost or extra else share), cuts, f"numbers lost {lost}, added {extra}" if lost or extra else ""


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
            heard = [w for s in asr.transcribe(librosa.resample(wav, orig_sr=sr, target_sr=16000), word_timestamps=True, language="en")[0] for w in s.words]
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
