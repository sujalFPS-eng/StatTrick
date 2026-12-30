"""What the voice should say against what Whisper heard. No models here, so it can be tested."""
import json
import re
import unicodedata
from collections import namedtuple
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
Word = namedtuple("Word", "word start end")
UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
SAME = {"nil": "zero", "gonna": "going", "kinda": "kind", "okay": "ok", "hes": "he", "its": "it", "versus": "against", "percent": ""}
SOUNDS = json.loads((ROOT / "voice/sounds.json").read_text())     # name -> how to say it, for names the voice gets wrong
ADDRESS = {"stat", "trick", "stattrick", "dot", "ver", "sell", "vercel", "app"}
ALIKE = {"two": ("to", "too"), "four": ("for",), "eight": ("ate",)}
ORDINAL = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
NUMBERS = set(UNITS[2:] + TENS[2:] + ["zero", "hundred", "thousand", "point"])


def spell(n: int) -> str:
    if n < 20:
        return UNITS[n]
    if n < 100:
        return TENS[n // 10] + (f" {UNITS[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{UNITS[n // 100]} hundred" + (f" and {spell(n % 100)}" if n % 100 else "")
    if n < 1_000_000:
        return f"{spell(n // 1000)} thousand" + (f"{' and' if n % 1000 < 100 else ''} {spell(n % 1000)}" if n % 1000 else "")
    return str(n)


def nth(n: int) -> str:
    """4 -> fourth, 21 -> twenty first."""
    rest, _, last = spell(n).rpartition(" ")
    return f"{rest} {ORDINAL.get(last) or (last[:-1] + 'ieth' if last.endswith('y') else last + 'th')}".strip()


def spoken(s: str, aloud: bool = False) -> str:
    """Numbers written out, so the voice never has to guess how to read them. Aloud: hard names respelled too."""
    for name, sound in SOUNDS.items() if aloud else ():
        s = re.sub(rf"\b{name}\b", sound, s)
    s = re.sub(r"(\d+)\.(\d+)", lambda m: f"{spell(int(m[1]))} point {' '.join(UNITS[int(d)] for d in m[2])}", s)
    s = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: nth(int(m[1])), re.sub(r"(?<=\d),(?=\d{3}\b)", "", s))       # 10,000 is one number
    return re.sub(r"\d+", lambda m: spell(int(m[0])), s)


def tokens(s: str) -> list[str]:
    s = re.sub(r"321\b", " 3 2 1", s)                 # a countdown, as Whisper writes it
    s = re.sub(r"(\d)\s?m\b", r"\1 million", s.lower().replace("€", " ").replace("$", " ").replace("£", " "))
    s = unicodedata.normalize("NFKD", spoken(s).replace("-", " ")).encode("ascii", "ignore").decode().replace("'", "")
    return [t for w in re.findall(r"[a-z]+", s) if (t := SAME.get(w, w)) and t not in ("euros", "euro", "and")]


def joined(heard) -> list[Word]:
    """Whisper cuts "0.4" and "vercel.app" in two: put them back together. And a score of two all is not "to all"."""
    out: list[Word] = []
    for w in heard:
        if out and re.match(r"all\b", w.word.strip()) and out[-1].word.strip().lower() == "to":
            out[-1] = out[-1]._replace(word=" two")   # "two all"
        if out and re.match(r"[.,'-]\w", w.word.strip()):
            out[-1] = Word(out[-1].word + w.word.strip(), out[-1].start, w.end)
        else:
            out.append(Word(w.word, w.start, w.end))
    return out


def judge(group: list[dict], heard, names: set[str]) -> tuple[float, list[tuple[int, int]] | None, str]:
    """How well a take matches, and which heard words belong to each beat."""
    want = [(t, i) for i, b in enumerate(group) for t in tokens(b.get("say", b["text"]))]
    got = [(t, k) for k, w in enumerate(heard) for t in tokens(w.word)]
    # Whisper spells names and the web address its own way, so those words are matched when they can be but never counted
    sm = SequenceMatcher(None, [t for t, _ in want], [t for t, _ in got], autojunk=False)
    pair = {a + n: b + n for a, b, size in sm.get_matching_blocks() for n in range(size)}
    for n, (t, _) in enumerate(want):                 # "any two yourself" is written "any to yourself": the word after a matched one may sound the same
        k = pair.get(n - 1, -2) + 1
        if n not in pair and 0 < k < len(got) and k not in set(pair.values()) and got[k][0] in ALIKE.get(t, ()):
            pair[n] = k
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
