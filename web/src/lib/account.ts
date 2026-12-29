/* An account for the games: who is logged in on this browser, and the calls that need it. Guests never use this file. */
import { API_URL } from "./api";
import { fetchFor, START_MS } from "./timed";
import type { Result, Save } from "./curler";
import type { GameKey } from "./nav";

export interface Account { token: string; name: string; /** What a friend types to add you. */ code: string }
export interface FriendRow { name: string; me: boolean; /** Points today, and how many of today's games are finished. */ today: number; games: number; week: number; total: number;
  /** Longest run in Higher or Lower without an end. */ run: number;
  /** Per game: points today (null = not played), this week, ever. Games never played are missing. */ by: Partial<Record<GameKey, [today: number | null, week: number, all: number]>> }
export interface FriendTable { rows: FriendRow[]; /** Which ways into the account exist. */ password: boolean; google: boolean; /** The invite in this link is from someone who is already a friend. */ invited: boolean }
/** One line of the public leaderboard. place: equal points share one. country: a code of lib/countries.ts. */
export interface BoardRow { place: number; name: string; country: string; points: number; me: boolean }
export interface Board { rows: BoardRow[]; /** Everyone with points, shown or not. */ players: number; /** null for a guest and for someone who hasn't joined. place: null without points on this board. */ me: { country: string; place: number | null; points: number } | null }

export const KEY = "stattrick.curler.account";
export function loadAccount(): Account | null {
  try { const a = JSON.parse(localStorage.getItem(KEY) ?? "null") as Account | null; return a?.token ? a : null; } catch { return null; }
}
export function storeAccount(a: Account | null) {
  try { if (a) localStorage.setItem(KEY, JSON.stringify(a)); else localStorage.removeItem(KEY); } catch { /* private mode: logged in until the page closes */ }
}

export class CallError extends Error { constructor(message: string, public status: number) { super(message); } }
/** POST with a body, GET without. Never cached. */
export async function call<T>(path: string, token?: string | null, body?: unknown, signal?: AbortSignal, ms = START_MS): Promise<T> {
  let r: Response;
  try {
    r = await fetchFor(ms, `${API_URL}${path}`, { signal, method: body === undefined ? "GET" : "POST", headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(token && { "X-Curler-Token": token }) }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch { throw new CallError("We can't reach the server. Try again in a few seconds.", 0); }
  if (!r.ok) {
    const b = (await r.json().catch(() => ({}))) as { detail?: unknown };
    throw new CallError(typeof b.detail === "string" ? b.detail : "That didn't work. Check what you typed.", r.status);
  }
  return r.json() as Promise<T>;
}

/* The server keeps a second copy of the login in a cookie, because Safari clears what a page saves itself (api/main.py). */
let told = "";
/** Renews that copy, once per visit. */
export function keepLogin(token: string) {
  if (told === token) return;
  told = token;
  fetch("/session", { headers: { "X-Curler-Token": token } }).catch(() => { told = ""; });
}
let asked: Promise<Account | null> | null = null;
/** The login from that copy, for a page that finds none of its own. Asks once per visit. */
export const keptLogin = () => (asked ??= fetch("/session").then(async (r) => (r.ok ? ((await r.json()) as { account: Account | null }).account : null)).catch(() => null));
/** The answer above is old news once someone is logged out: using it again would log them back in. */
export const forgetKept = () => { asked = Promise.resolve(null); };
export function endLogin() {
  forgetKept();
  told = "";
  fetch("/session/end", { method: "POST", keepalive: true }).catch(() => undefined);
}

/** The browser's save with everything the account knows. The account's result wins: it was there first. */
export const merged = (s: Save, results: Record<string, Result>): Save => ({ ...s, results: { ...s.results, ...results } });
