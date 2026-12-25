/* Sign in with Google without any of Google's code on our pages: the browser goes to Google and comes back to
   /play/google with a one-time code, which our API swaps for who it was (api/google.py). */
import type { Account } from "./account";

export const BACK = "/play/google";
export type Way = "in" | "connect";
/** What this tab remembers while the person is at Google. */
export interface Trip { state: string; nonce: string; verifier: string; /** The page to go back to. */ from: string; way: Way }

const KEY = "stattrick.google";
const b64 = (a: Uint8Array) => btoa(String.fromCharCode(...a)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const random = () => b64(crypto.getRandomValues(new Uint8Array(32)));

/** Google refuses to open inside other apps' own browsers, which is where links in Instagram or TikTok open. */
export const inAppBrowser = (agent: string) => /Instagram|FBAN|FBAV|FB_IAB|musical_ly|BytedanceWebview|TikTok|Twitter|Snapchat|Pinterest\/|Line\/|; wv\)/i.test(agent);

export function googleUrl(client: string, origin: string, trip: Trip, challenge: string): string {
  // openid needs profile or email beside it; profile is the smaller one, and the API drops what it says
  const q = { client_id: client, redirect_uri: origin + BACK, response_type: "code", scope: "openid profile", state: trip.state, nonce: trip.nonce, code_challenge: challenge, code_challenge_method: "S256", prompt: "select_account" };
  return `https://accounts.google.com/o/oauth2/v2/auth?${new URLSearchParams(q)}`;
}

export async function goToGoogle(client: string, way: Way) {
  const trip: Trip = { state: random(), nonce: random(), verifier: random(), from: window.location.pathname + window.location.search, way };
  sessionStorage.setItem(KEY, JSON.stringify(trip));                    // without it we couldn't tell our own return from someone else's link
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(trip.verifier));
  window.location.assign(googleUrl(client, window.location.origin, trip, b64(new Uint8Array(hash))));
}

/** The trip this return belongs to, once. null = not one that started in this tab. */
export function takeTrip(state: string | null): Trip | null {
  try {
    const t = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as Trip | null;
    sessionStorage.removeItem(KEY);
    return t && state && t.state === state && /^\/(?!\/)/.test(t.from) ? t : null;
  } catch { return null; }
}

export type Answer = Account | { ticket: string };
