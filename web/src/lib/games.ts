/* Higher or Lower, Back Four and Clean Sheet: types, points and what this browser remembers. Curler has its own file. No React and no DOM in the rules. */
import type { GameKey } from "./nav";

/** The games that share one way of keeping results. */
export type DailyKey = Exclude<GameKey, "curler">;
export interface Result { /** g right, x wrong. duel: one per pair; four: one per try; sheet: one per square. */ marks: string; /** Finished on its own day. */ daily: boolean }

export interface Side { id: number; name: string; club: string | null; shirt: number | null; legend: boolean; value: number | string }
export interface Pair { kind: "value" | "goals" | "caps" | "intl" | "age" | "height"; question: string; a: Side; b: Side }
export interface DuelPuzzle { date: string; number: number; pairs: Pair[] }
export interface Topic { kind: string; value: string | number; label: string }
export interface Group extends Topic { ids: number[]; /** Others of the sixteen who fit it too. */ also?: number[] }
export interface FourPuzzle { date: string; number: number; players: [id: number, name: string][]; groups: Group[] }
export interface SheetPuzzle { date: string; number: number; rows: Topic[]; cols: Topic[] }
export interface Check { ok: boolean | null; id: number; name: string; clubs: string[]; country: string | null; misses: string[] }
export type DeckCard = [id: number, name: string, club: string | null, shirt: number | null, value: number];

export const PAIRS = 10, MISTAKES = 4, SQUARES = 9;
/** All four groups with 0, 1, 2 or 3 mistakes. api/daily.py has the same rules. */
export const FOUR = [100, 80, 60, 40];
const count = (m: string, c: string) => m.split(c).length - 1;
export function points(game: DailyKey, marks: string): number {
  const n = count(marks, "g");
  if (game === "four") return n === 4 ? FOUR[count(marks, "x")] : 10 * n;
  return 10 * n + (game === "sheet" && n === SQUARES ? 10 : 0);
}

/** Which of the two is the right answer. For age the older one: the earlier birthday. */
export const right = (p: Pair): "a" | "b" => (p.kind === "age" ? p.a.value < p.b.value : p.a.value > p.b.value) ? "a" : "b";
/** The group these four make, or how close they come. real: they do share a group, but these aren't the four that let the rest work out. */
export function judge(groups: Group[], four: number[]): { group: Group | null; oneAway: boolean; real: boolean } {
  const best = groups.map((g) => ({ g, n: g.ids.filter((i) => four.includes(i)).length })).sort((a, b) => b.n - a.n)[0];
  return { group: best.n === 4 ? best.g : null, oneAway: best.n === 3, real: best.n < 4 && groups.some((g) => four.every((i) => g.ids.includes(i) || g.also?.includes(i))) };
}
export const sameFour = (a: number[], b: number[]) => a.length === b.length && a.every((x) => b.includes(x));
export const fourOver = (marks: string) => count(marks, "g") === 4 || count(marks, "x") === MISTAKES;

/** Half-played or just finished games, to draw them again. */
export interface DuelGame { picks: ("a" | "b")[] }
export interface FourGame { tries: number[][] }
export interface SheetGame { squares: ([id: number, name: string] | null)[]; used: number; done: boolean; wrong: Check[] }
export interface Plays { v: 1; results: Record<string, Result>; open: Record<string, DuelGame | FourGame | SheetGame>; /** Longest run in Higher or Lower without an end. */ best: number }

export const playKey = (game: DailyKey, day: string) => `${game}:${day}`;
export const NO_PLAYS: Plays = { v: 1, results: {}, open: {}, best: 0 };
export const playTotal = (p: Plays) => Object.entries(p.results).reduce((a, [k, r]) => a + points(k.split(":")[0] as DailyKey, r.marks), 0);
/** A finished game. Playing it again keeps the first result. */
export const finish = (p: Plays, game: DailyKey, day: string, marks: string, today: string): Plays => {
  const k = playKey(game, day);
  return p.results[k] ? p : { ...p, results: { ...p.results, [k]: { marks, daily: day === today } } };
};
/** The latest earlier puzzle not finished yet, so there's always more to play. */
export const earlier = (days: string[], p: Plays, game: DailyKey, today: string, now: string) => [...days].reverse().find((d) => d < today && d !== now && !p.results[playKey(game, d)]) ?? null;

export const ORDER: GameKey[] = ["curler", "duel", "four", "sheet"];
/** The next of today's games still to play, going round from this one. */
export function nextGame(done: Set<GameKey>, from: GameKey): GameKey | null {
  const i = ORDER.indexOf(from);
  return [...ORDER.slice(i + 1), ...ORDER.slice(0, i)].find((g) => !done.has(g)) ?? null;
}

export function shareText(name: string, game: DailyKey, number: number, marks: string, address: string): string {
  const icons = [...marks].map((c) => (c === "g" ? "⚽" : game === "sheet" ? "▫" : "✖")), title = `${name} ${number > 0 ? `#${number}` : "practice"}`;
  if (game === "sheet") return [`${title}: ${count(marks, "g")} of 9`, icons.slice(0, 3).join(" "), icons.slice(3, 6).join(" "), icons.slice(6).join(" "), address].join("\n");
  return [`${title}: ${game === "duel" ? `${count(marks, "g")} of 10` : `${points(game, marks)} points`}`, icons.join(" "), address].join("\n");
}

const KEY = "stattrick.plays.v1", KEEP = 12;
export function loadPlays(): Plays {
  try { const p = JSON.parse(localStorage.getItem(KEY) ?? "null") as Plays | null; return p?.v === 1 ? { ...NO_PLAYS, ...p } : NO_PLAYS; } catch { return NO_PLAYS; }
}
/** False when the browser refuses to store. */
export function storePlays(p: Plays): boolean {
  const recent = Object.keys(p.open).slice(-KEEP);
  try { localStorage.setItem(KEY, JSON.stringify({ ...p, open: Object.fromEntries(recent.map((k) => [k, p.open[k]])) })); return true; } catch { return false; }
}
