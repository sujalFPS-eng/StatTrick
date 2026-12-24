/* Curler, the daily game: its types, its rules and what this browser remembers. No React and no DOM in the rules, so they can be tested alone. */
export const TURNS = 6;
export const minute = (turn: number) => turn * 15;                    // turn 1 is the 15th minute, turn 6 the 90th

export interface Spell { from: string; to: string; games: number; goals: number }
export type Pt = [date: string, value: number];
export interface LineClue { kind: "line"; points: Pt[]; moves: string[]; position: string; group: string; /** A legend: years, games and goals at each club, because there are no market prices. */ spells?: Spell[] | null }
/** trophies: [competition, times won], biggest first; [] = none yet, null = not known. */
export interface HonoursClue { kind: "honours"; country: string; trophies: [string, number][] | null }
/** Senior clubs before 2015, where the line starts. null = not known; a hidden club is null inside the list. */
export type Early = (string | null)[] | null;
export interface PathClue { kind: "path"; clubs: (string | null)[]; early?: Early }
export interface MatesClue { kind: "mates"; teammates: string[]; clubs: string[]; early?: Early }
export interface SeasonClue { kind: "season"; /** season to foot are null for a legend. */ season: string | null; games: number | null; minutes: number | null; goals: number | null; assists: number | null; caps: number; intl_goals: number; foot: string | null; height: number }
export interface InitialsClue { kind: "initials"; initials: string; shirt: number | null }
export type Clue = LineClue | HonoursClue | PathClue | MatesClue | SeasonClue | InitialsClue;
/** date: the day, or the key of an extra puzzle ("x-…", which has no number). */
export interface Puzzle { date: string; number: number | null; turns: number; clue: LineClue }
export interface Chips { age: "older" | "younger" | "same"; position: boolean | null; group: string | null; country: boolean | null; country_name: string | null; club: boolean }
export interface Guess { id: number; name: string; page: string | null; points: Pt[]; chips: Chips }
export interface Answer { id: number; name: string; page: string | null; clues: Clue[] }
export interface TurnResult { correct: boolean; guess: Guess | null; clue: Clue | null; answer: Answer | null }

/** One puzzle in progress or just finished: enough to redraw it without asking the server again. */
export interface Game { puzzle: Puzzle; turns: TurnResult[]; /** Started on its own day, so it counts for the streak and the season. */ daily: boolean }
/** A finished puzzle: marks per turn (x wrong, s skipped, g goal). */
export interface Result { marks: string; daily: boolean }
export interface Save { v: 1; games: Record<string, Game>; results: Record<string, Result>; seen?: boolean }

export const over = (g: Game) => !!g.turns.length && !!g.turns[g.turns.length - 1].answer;
export const marks = (g: Game) => g.turns.map((t) => (t.correct ? "g" : t.guess ? "x" : "s")).join("");
/** Points for finding the player on turn 1, 2… 6: the earlier, the more. api/game.py has the same list. */
export const POINTS = [100, 80, 60, 40, 20, 10];
export const points = (m: string) => (m.endsWith("g") ? POINTS[m.length - 1] : 0);
/** Found by half-time is a win, later a draw. */
export const letter = (m: string): "W" | "D" | "L" => (!m.endsWith("g") ? "L" : m.length <= 3 ? "W" : "D");
/** Every point ever, extra and training puzzles too. */
export const total = (results: Record<string, Result>) => Object.values(results).reduce((a, r) => a + points(r.marks), 0);
export const isExtra = (key: string) => key.startsWith("x-");
/** The next extra puzzle: the one left half-played, or one of the easiest ten not opened yet. null when all are played. */
export function nextExtra(keys: string[], s: Save, random = Math.random): string | null {
  const begun = keys.find((k) => s.games[k] && !s.results[k]), left = begun ? [begun] : keys.filter((k) => !s.results[k]).slice(0, 10);
  return left.length ? left[Math.floor(random() * left.length)] : null;
}

const DAY = 86_400_000;
export const isoDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const num = (iso: string) => Math.round(Date.parse(`${iso}T00:00:00Z`) / DAY);

export interface Streak { now: number; best: number; subs: number; /** A substitute covered yesterday. */ covered: boolean }
/** Days finished in a row, win or lose. Every 7 finished days earn a substitute (at most 2) that covers a missed day by itself. */
export function streak(results: Record<string, Result>, today: string): Streak {
  const days = Object.keys(results).filter((d) => results[d].daily && d <= today).sort();
  let now = 0, best = 0, subs = 0, covered = false;
  if (!days.length) return { now, best, subs, covered };
  const done = new Set(days.map(num)), end = num(today);
  let finished = 0;
  for (let d = num(days[0]); d <= end; d++) {
    covered = false;
    if (done.has(d)) {
      now++; finished++; best = Math.max(best, now);
      if (finished % 7 === 0) subs = Math.min(2, subs + 1);
    } else if (d < end) {                                             // today isn't missed until it's over
      if (subs > 0 && now > 0) { subs--; covered = d === end - 1; } else { now = 0; finished = 0; }
    } else covered = !done.has(d - 1) && now > 0;
  }
  return { now, best, subs, covered };
}

export const SEASON = 38;
export interface Season { number: number; played: number; points: number; form: string[]; title: string | null }
export const titleFor = (pts: number) => (pts >= 2600 ? "Champions" : pts >= 2000 ? "Champions League places" : pts >= 1400 ? "Europa League places" : pts >= 900 ? "Mid-table" : "Relegation battle");
/** A season is 38 games played, so a missed day costs nothing. */
export function season(results: Record<string, Result>): Season {
  const all = Object.keys(results).filter((d) => results[d].daily).sort().map((d) => results[d].marks);
  const n = all.length ? Math.floor((all.length - 1) / SEASON) : 0, mine = all.slice(n * SEASON);
  const pts = mine.reduce((a, m) => a + points(m), 0);
  return { number: n + 1, played: mine.length, points: pts, form: mine.slice(-5).map(letter), title: mine.length === SEASON ? titleFor(pts) : null };
}

export interface Stats { played: number; solved: number; wins: number; /** Solved at 15', 30'… 90'. */ byTurn: number[] }
export function stats(results: Record<string, Result>): Stats {
  const all = Object.values(results).filter((r) => r.daily).map((r) => r.marks), byTurn = Array<number>(TURNS).fill(0);
  all.forEach((m) => { if (m.endsWith("g")) byTurn[m.length - 1]++; });
  return { played: all.length, solved: byTurn.reduce((a, b) => a + b, 0), wins: all.filter((m) => letter(m) === "W").length, byTurn };
}

export const puzzleName = (n: number | null, preseason = 14) => (n === null ? "Extra time" : n > 0 ? `#${n}` : `Pre-season ${n + preseason}`);
/** Spoiler-free result to paste in a chat. */
export function shareText(n: number | null, m: string, run: number, address: string): string {
  const icons = { x: "✖", s: "⏭", g: "⚽" } as Record<string, string>;
  const row = [...m].map((c) => icons[c]).join(" ") + " ▫".repeat(TURNS - m.length);
  return [`Curler ${puzzleName(n)} ${m.endsWith("g") ? `⚽ ${minute(m.length)}'` : "full time, no goal"}`, row, `${run > 1 ? `Streak ${run} · ` : ""}${address}`].join("\n");
}

/** "4 × La Liga, Champions League". */
export const trophyText = (ts: [string, number][], most: number) => ts.slice(0, most).map(([n, k]) => (k > 1 ? `${k} × ${n}` : n)).join(", ") + (ts.length > most ? ` and ${ts.length - most} more` : "");

/** The guess that had most in common with the answer; the later one on a tie. */
export function closest(turns: TurnResult[]): Guess | null {
  const score = (c: Chips) => +(c.age === "same") + +(c.position === true) + +(c.country === true) + +c.club;
  return turns.reduce<Guess | null>((a, t) => (t.guess && (!a || score(t.guess.chips) >= score(a.chips)) ? t.guess : a), null);
}

const LETTERS: Record<string, string> = { ø: "o", ı: "i", đ: "d", ð: "d", ł: "l", ß: "ss", æ: "ae", œ: "oe", þ: "th" };
export const fold = (s: string) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[øıđðłßæœþ]/g, (c) => LETTERS[c]).replace(/['’.]/g, "").replace(/-/g, " ").trim();
export type Candidate = [id: number, name: string, club: string | null, born: number];
/** Names where every typed word starts a word of the name. The list comes best known first and stays that way. */
export function search(list: Candidate[], keys: string[], q: string, limit = 8): Candidate[] {
  const words = fold(q).split(/\s+/).filter(Boolean);
  if (!words.length || fold(q).length < 2) return [];
  const out: Candidate[] = [];
  for (let i = 0; i < list.length && out.length < limit; i++) if (words.every((w) => keys[i].includes(` ${w}`))) out.push(list[i]);
  return out;
}

/* ---------- this browser's memory ---------- */
const KEY = "stattrick.curler.v1", KEEP = 8;
export const EMPTY: Save = { v: 1, games: {}, results: {} };
const KINDS = new Set(["line", "honours", "path", "season", "mates", "initials"]);
/** A game saved under an older set of clues can't be drawn any more: it starts again, and its result stays. */
const current = (g: Game) => g.turns.every((t) => (!t.clue || KINDS.has(t.clue.kind)) && (!t.answer || t.answer.clues.every((c) => KINDS.has(c.kind))));
export function load(): Save {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) ?? "null") as Save | null;
    return s?.v === 1 ? { ...s, games: Object.fromEntries(Object.entries(s.games).filter(([, g]) => current(g))) } : EMPTY;
  } catch { return EMPTY; }
}
/** False when the browser refuses to store (private mode, full). */
export function store(s: Save): boolean {
  const all = Object.keys(s.games), days = all.filter((d) => !isExtra(d)).sort(), open = days.filter((d) => !over(s.games[d]));
  const keep = new Set([...open.slice(-KEEP), ...days.slice(-KEEP), ...all.filter(isExtra).slice(-3)]);            // lines are big; a result is a few letters and stays for good
  try { localStorage.setItem(KEY, JSON.stringify({ ...s, games: Object.fromEntries(all.filter((d) => keep.has(d)).map((d) => [d, s.games[d]])) })); return true; } catch { return false; }
}
/** Adds a turn, and the result when it ends the game. A replayed puzzle keeps its first result. */
export function play(s: Save, date: string, t: TurnResult): Save {
  const was = s.games[date], g = { ...was, turns: [...was.turns, t] };
  return { ...s, games: { ...s.games, [date]: g }, results: over(g) && !s.results[date] ? { ...s.results, [date]: { marks: marks(g), daily: g.daily } } : s.results };
}
