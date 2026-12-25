/* 1v1 matches: what the server sends (api/matches.py), the rules in words, and this browser's keys to its matches. No React. */
import type { Chips, Clue } from "./curler";
import type { Group, Pair, Side, Topic } from "./games";
import type { GameKey } from "./nav";

/** One answer. ok: null = a guess that costs nothing. t: seconds into the round. */
export interface Move { t: number; pts: number; ok: boolean | null; g: "a" | "b" | number | number[]; name?: string; chips?: Chips; label?: string; /** Three of the four were right. */ close?: boolean; square?: number; misses?: string[] }
export interface Run { moves: Move[]; done: boolean; points: number }
/** What you may know about the other side while the round goes on. marks: g right, x wrong; empty in Higher or Lower. */
export interface Glimpse { done: boolean; marks: string; points: number; squares?: number[] | null }
export type PairQuestion = Omit<Pair, "a" | "b"> & { a: Omit<Side, "value">; b: Omit<Side, "value"> };
export interface Question { kind?: Pair["kind"]; question?: string; a?: Omit<Side, "value">; b?: Omit<Side, "value">; clues?: Clue[]; players?: [id: number, name: string][]; rows?: Topic[]; cols?: Topic[] }
export interface Answer { kind?: Pair["kind"]; question?: string; a?: Side; b?: Side; id?: number; name?: string; page?: string | null; clues?: Clue[]; players?: [id: number, name: string][]; groups?: Group[]; rows?: Topic[]; cols?: Topic[]; could?: [count: number, names: string[]][] }
export interface Round { n: number; start: number; limit: number; double: boolean; question: Question; mine: Run | null; theirs: Glimpse | null }
/** theirs: null while the other side still has to be played. */
export interface Played { n: number; double: boolean; answer: Answer; mine: Run; theirs: Run | null }
export interface Card { id: string; game: GameKey; of: number; phase: "card"; host: string; full: boolean; /** The one friend it is meant for. */ only: string | null; played: boolean; closed: boolean }
export interface View {
  id: string; game: GameKey; v: number; now: number; of: number; closed: boolean;
  phase: "lobby" | "countdown" | "round" | "reveal" | "waiting" | "over"; mode: "live" | "apart" | null;
  me: { name: string; guest: boolean; total: number };
  rival: { name: string; guest: boolean; joined: boolean; here: boolean; started: boolean; /** So far, as far as you may know; null before they start. */ total: number | null; /** Their points once they've finished. */ final: number | null } | null;
  round: Round | null; /** The next round. Its question comes about a second before the start, so both see it at the same moment. */ ahead: (Omit<Round, "mine" | "theirs" | "question"> & { question: Question | null }) | null;
  last: Played | null; played: Played[]; /** The rematch. */ next: string | null;
}
export interface Rival { name: string; friend: boolean; won: number; drew: number; lost: number }
export interface MatchRow { id: string; game: GameKey; rival: string | null; mine: number | null; theirs: number | null; at: string }
export interface Matches { rivals: Rival[]; open: MatchRow[]; recent: MatchRow[] }

export const PENALTY = 5;
/** How many players a Curler match can have. api/matches.py has the same list. */
export const LENGTHS = [3, 5, 10];
/** The rules of each game in a match, as short as they get. */
export const RULES: Record<GameKey, (rounds: number) => string> = {
  duel: () => "Ten pairs, ten seconds each. Tap the right one. The last pair counts double.",
  curler: (rounds) => `${{ 3: "Three", 5: "Five", 10: "Ten" }[rounds] ?? rounds} mystery players, a minute each. You get a new clue every 10 seconds, and a wrong guess costs you 5. The last player counts double.`,
  four: () => "The same 16 players for both of you, and three minutes to find the four groups. Four mistakes and you're out.",
  sheet: () => "The same grid for both of you, and three minutes to fill it. A wrong player costs you 5 seconds.",
};
export const POINTS_RULE = "100 points for a right answer, and up to 50 more for being quick.";

export const matchLink = (id: string) => `${window.location.origin}/play/1v1/${id}`;
export const outcome = (mine: number, theirs: number): "W" | "D" | "L" => (mine > theirs ? "W" : mine < theirs ? "L" : "D");
/** Still to be played by you: a friend's challenge, or one they have already finished. */
export const yourTurn = (m: MatchRow) => m.mine === null && m.rival !== null;
const n = (x: number) => x.toLocaleString("en-GB");
export function resultText(game: string, me: number, rival: string, them: number, link: string): string {
  return [`${game} 1v1: ${n(me)}–${n(them)} against ${rival} ${{ W: "🏆", D: "🤝", L: "😤" }[outcome(me, them)]}`, link].join("\n");
}
export const dareText = (game: string, points: number | null) => (points === null ? `Play me at ${game} on StatTrick. Same questions, same clock.` : `I got ${n(points)} points at ${game} on StatTrick. Same questions for you: beat me.`);

/* ---------- this browser's seats ---------- */
const KEYS = "stattrick.match.keys", NAME = "stattrick.match.name", KEEP = 40;
export interface Seat { id: string; key: string; game: GameKey; at: number }
export function seats(): Seat[] {
  try { const s = JSON.parse(localStorage.getItem(KEYS) ?? "[]") as Seat[]; return Array.isArray(s) ? s : []; } catch { return []; }
}
const held = new Map<string, string>();          // for a browser that refuses to store: good until the page closes
export const keyOf = (id: string) => held.get(id) ?? seats().find((s) => s.id === id)?.key ?? null;
export function keepSeat(id: string, key: string, game: GameKey) {
  held.set(id, key);
  try { localStorage.setItem(KEYS, JSON.stringify([{ id, key, game, at: Date.now() }, ...seats().filter((s) => s.id !== id)].slice(0, KEEP))); } catch { /* see held */ }
}
/** For whoever plays here next. */
export function forgetSeats() { held.clear(); try { localStorage.removeItem(KEYS); localStorage.removeItem(NAME); } catch { /* nothing kept */ } }
export const guestName = () => { try { return localStorage.getItem(NAME) ?? ""; } catch { return ""; } };
export const keepGuestName = (name: string) => { try { localStorage.setItem(NAME, name); } catch { /* asked again next time */ } };
