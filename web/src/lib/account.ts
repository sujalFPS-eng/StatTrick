/* An account for the games: who is logged in on this browser, and the calls that need it. Guests never use this file. */
import { API_URL } from "./api";
import type { Result, Save } from "./curler";

export interface Account { token: string; name: string; /** What a friend types to add you. */ code: string }
export interface FriendRow { name: string; me: boolean; /** Points today, and how many of today's games are finished. */ today: number; games: number; week: number; total: number }

const KEY = "stattrick.curler.account";
export function loadAccount(): Account | null {
  try { const a = JSON.parse(localStorage.getItem(KEY) ?? "null") as Account | null; return a?.token ? a : null; } catch { return null; }
}
export function storeAccount(a: Account | null) {
  try { if (a) localStorage.setItem(KEY, JSON.stringify(a)); else localStorage.removeItem(KEY); } catch { /* private mode: logged in until the page closes */ }
}

export class CallError extends Error { constructor(message: string, public status: number) { super(message); } }
/** POST with a body, GET without. Never cached. */
export async function call<T>(path: string, token?: string | null, body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`${API_URL}${path}`, { method: body === undefined ? "GET" : "POST", headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(token && { "X-Curler-Token": token }) }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch { throw new CallError("We can't reach the server. Try again in a few seconds.", 0); }
  if (!r.ok) {
    const b = (await r.json().catch(() => ({}))) as { detail?: unknown };
    throw new CallError(typeof b.detail === "string" ? b.detail : "That didn't work. Check what you typed.", r.status);
  }
  return r.json() as Promise<T>;
}

/** The browser's save with everything the account knows. The account's result wins: it was there first. */
export const merged = (s: Save, results: Record<string, Result>): Save => ({ ...s, results: { ...s.results, ...results } });
