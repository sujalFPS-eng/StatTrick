"""Sound for a video: voice + effects at the moments the pictures ask for + a quiet beat, to build/<id>/mix.wav.
Every sound is made here from sine waves and noise, so there is nothing to license."""
import json, subprocess, sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, firwin2, oaconvolve, sosfilt, welch

SR, ROOT = 48000, Path(__file__).resolve().parents[1]
rng = np.random.default_rng(7)
tt = lambda d: np.arange(int(d * SR)) / SR
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
noise = lambda d: rng.standard_normal(int(d * SR))
filt = lambda x, f, kind: sosfilt(butter(2, f, kind, fs=SR, output="sos"), x)
tone = lambda f, d, k: np.sin(2 * np.pi * f * tt(d)) * np.exp(-tt(d) * k)
slide = lambda a, b, d, k: np.sin(2 * np.pi * np.cumsum(b + (a - b) * np.exp(-tt(d) * k)) / SR)
fade = lambda x, a=.004, r=.02: x * np.minimum(1, np.arange(len(x)) / (a * SR)) * np.minimum(1, np.arange(len(x))[::-1] / (r * SR))
SCALE = [0, 2, 4, 7, 9]


def pop(i=0): f = hz(62 + 12 * (i // 5 % 3) + SCALE[i % 5]); return fade(tone(f, .22, 22) * .5 + tone(2 * f, .22, 34) * .22 + np.pad(filt(noise(.02), 2500, "high"), (0, int(.22 * SR) - int(.02 * SR))) * .06)
def tick(_=0): return fade(tone(1900, .05, 90) * .35 + tone(950, .05, 70) * .3)
def thud(_=0): return fade(slide(170, 62, .32, 30) * np.exp(-tt(.32) * 11) * .8 + np.pad(filt(noise(.03), 900, "low"), (0, int(.32 * SR) - int(.03 * SR))) * .5)
def boom(_=0): d = 1.1; return fade(slide(150, 42, d, 16) * np.exp(-tt(d) * 4.2) * 1.0 + filt(noise(d), 500, "low") * np.exp(-tt(d) * 9) * .8 + tone(hz(74), d, 5) * .12 + tone(hz(81), d, 5) * .1)
def kick(_=0): return fade(slide(260, 80, .2, 40) * np.exp(-tt(.2) * 18) * .8 + np.pad(filt(noise(.04), 1800, "low"), (0, int(.2 * SR) - int(.04 * SR))) * .6)
def crash(_=0):
    out = np.zeros(int(.9 * SR))
    for _i in range(11): h = fade(slide(300 + rng.random() * 260, 170, .09, 50) * np.exp(-tt(.09) * 40)) * (.25 + rng.random() * .3); a = int(rng.random() ** 1.5 * .75 * SR); out[a:a + len(h)] += h
    return out * .8
def whoosh(_=0):
    d = .55; n, t = noise(d), tt(d) / d; env = np.sin(np.pi * t ** .8) ** 2; low, high = filt(n, [250, 900], "band"), filt(n, [900, 4200], "band"); return fade((low * (1 - t) + high * t * .7) * env * .55)
def rise(_=0): out = np.zeros(int(.8 * SR)); [out.__setitem__(slice(a, a + len(p)), out[a:a + len(p)] + p * .7) for a, p in ((int(i * .07 * SR), pop(5 + i)) for i in range(5))]; return out
def down(_=0): return fade(slide(420, 110, .6, 5) * np.exp(-tt(.6) * 4) * .4)
def whistle(_=0): d = .3; t = tt(d); return fade(np.sin(2 * np.pi * 2350 * t + 5 * np.sin(2 * np.pi * 38 * t)) * .16 + filt(noise(d), [2200, 2700], "band") * .1, .01, .06)
def crowd(_=0): d = 3.4; n = filt(noise(d), [350, 2100], "band"); t = tt(d); return fade(n * np.minimum(1, t / .25) * np.exp(-np.maximum(0, t - .9) * 1.3) * (1 + .25 * np.sin(2 * np.pi * 7 * t)) * .6, .05, .3)
def sting(_=0): return fade(sum(np.pad(tone(hz(m), 2 - i * .08, 2.4) * .2 + tone(2 * hz(m), 2 - i * .08, 4) * .06, (int(i * .08 * SR), 0))[:int(2 * SR) - SR // 50] for i, m in enumerate((62, 69, 74, 78))))


def beat(d, seed):
    """Four chords over a soft kick, hats and a plucked line. Tempo and key change from video to video."""
    bpm, key = [100, 96, 104, 92][seed % 4], [50, 48, 52, 45][seed % 4]; q = 60 / bpm; out = np.zeros(int((d + 4) * SR)); prog = [(0, 3, 7), (-4, 0, 3), (3, 7, 10), (-2, 2, 5)]
    def put(t, x, g=1.0): a = int(t * SR); x = x[: max(0, len(out) - a)]; out[a:a + len(x)] += x * g
    hat, bar = fade(filt(noise(.05), 7000, "high") * np.exp(-tt(.05) * 80)), 0
    while bar * 4 * q < d:
        t0, ch = bar * 4 * q, prog[bar % 4]
        pad = sum(np.sin(2 * np.pi * hz(key + 12 + n) * (1 + dt) * tt(4 * q)) for n in ch for dt in (0, .003)); put(t0, fade(filt(pad, 900, "low"), .25, .3), .035)
        for s in range(8):
            if s % 4 == 0: put(t0 + s * q / 2, thud(), .3)
            if s % 2: put(t0 + s * q / 2, hat, .05)
            if s in (0, 3, 6): put(t0 + s * q / 2, fade(tone(hz(key - 12 + ch[0]), .4, 5)), .3)
            put(t0 + s * q / 2, fade(filt(tone(hz(key + 24 + ch[[0, 2, 1, 2, 0, 1, 2, 1][s]]), .3, 14), 2400, "low")), .07 if bar else 0)
        bar += 1
    return out[: round(d * SR)]


# How loud speech is from 80 Hz up, in thirds of an octave (Byrne 1994), with the lift at 3 to 6 kHz a close studio microphone gives
STUDIO = dict(zip((80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000),
                  (43.5, 54.4, 57.7, 56.8, 60.2, 60.3, 59, 60.5, 60.5, 59.5, 56.8, 53.7, 53, 52.5, 52, 53, 53, 51.5, 49, 46.5, 44.5, 42.5, 39, 35)))


def studio(x):
    """Bends the voice towards the balance of a studio recording: less boxy, clearer, some air. A quiet or missing band is only helped so far."""
    loud = np.sqrt(np.convolve(x ** 2, np.ones(2400) / 2400, "same")); f, p = welch(x[loud > .25 * np.percentile(loud, 95)], SR, nperseg=8192)
    fs = np.array(list(STUDIO)); has = np.array([10 * np.log10(p[(f >= c / 2 ** (1 / 6)) & (f < c * 2 ** (1 / 6))].sum() + 1e-15) for c in fs]); gain = np.array(list(STUDIO.values())) - has
    gain -= np.average(gain, weights=(fs > 200) & (fs < 3000)); gain = np.convolve(np.pad(gain, 1, "edge"), (.25, .5, .25), "valid"); gain = np.clip(gain * .85, -6, np.select([fs < 1500, fs < 7000], [2, 8], 12))
    print("studio", " ".join(f"{c}:{g:+.0f}" for c, g in zip(fs[::3], gain[::3])))
    grid = np.linspace(0, SR / 2, 1025); curve = np.interp(np.log(np.maximum(grid, 20)), np.log(fs), gain, right=gain[-1] - 6)
    return oaconvolve(x, firwin2(2049, grid, 10 ** (curve / 20), fs=SR), "same")


def main(vid):
    b = ROOT / "build" / vid; plan = json.loads((b / "sfx.json").read_text()); n = int(plan["end"] * SR)
    run = lambda src, chain, to: subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(b / src), "-af", chain, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_f32le", str(b / to)], check=True)
    run("voice.wav", "highpass=f=70", "clean.wav"); wavfile.write(b / "even.wav", SR, studio(wavfile.read(b / "clean.wav")[1].astype(float)).astype(np.float32))
    run("even.wav", "aexciter=amount=1:drive=4:freq=6500:ceil=14000,deesser=i=0.3:m=0.5:f=0.5,acompressor=threshold=-22dB:ratio=3:attack=8:release=110:knee=5:makeup=2,loudnorm=I=-15:TP=-2:LRA=7", "v48.wav")
    voice = wavfile.read(b / "v48.wav")[1].astype(float); voice = np.pad(voice, (0, max(0, n - len(voice))))[:n]
    fx = np.zeros(n + SR * 5)
    for at, name, *i in plan["sfx"]:
        x = globals()[name](*(i or [0])); a = max(0, int(at * SR)); x = x[: max(0, len(fx) - a)]; fx[a:a + len(x)] += x
    env = np.sqrt(np.convolve(np.pad(voice[::48] ** 2, 0), np.ones(180) / 180, "same")); duck = np.interp(np.arange(n), np.arange(len(env)) * 48, 1 / (1 + 9 * env))
    music = beat(n / SR, sum(map(ord, vid))); end = np.minimum(1, np.arange(n)[::-1] / (.6 * SR))
    mix = voice + fx[:n] * .36 * (.55 + .45 * duck) + music * .85 * duck * end; mix = np.tanh(mix * .95)
    left, right = mix + np.roll(music, 380) * .12, mix + np.roll(music, 90) * .12; wavfile.write(b / "raw.wav", SR, np.stack([left, right], 1).astype(np.float32))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(b / "raw.wav"), "-af", "loudnorm=I=-14:TP=-1.2:LRA=9", "-ar", str(SR), str(b / "mix.wav")], check=True)


if __name__ == "__main__":
    main(sys.argv[1])
