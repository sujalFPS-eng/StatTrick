/** Counts how the app is used, for the private page /numbers. Only a name is sent ("chart"), never who it was:
 *  api/counts.py adds it to that day's total. Page views and where they came from are counted by Vercel. */
import { API_URL } from "./api";
import type { GameKey } from "./nav";

export type Counted = "chart" | "picture" | "clip" | `game:${GameKey | "1v1"}`;
/** Our own test robots, and a page run on somebody's own computer, are not visitors. */
const real = () => !navigator.webdriver && !/^(localhost|127\.|192\.168\.)/.test(location.hostname);

const send = (what: string) => {
  if (real()) fetch(`${API_URL}/count`, { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ what }) }).catch(() => { /* a lost count is no trouble */ });
};
export const count = (what: Counted) => send(what);

const SITES: [string, RegExp][] = [["instagram", /(^|\.)instagram\.com$/], ["tiktok", /(^|\.)tiktok\.com$/], ["youtube", /(^|\.)(youtube\.com|youtu\.be)$/], ["x", /(^|\.)(t\.co|twitter\.com|x\.com)$/], ["google", /(^|\.)google\.[a-z.]+$/],
  ["reddit", /(^|\.)(reddit\.com|redd\.it)$/], ["linkedin", /(^|\.)(linkedin\.com|lnkd\.in)$/], ["chat", /(^|\.)(whatsapp\.com|telegram\.org|t\.me|discord\.com|messenger\.com)$/]];
const APPS: [string, RegExp][] = [["instagram", /Instagram/], ["tiktok", /musical_ly|BytedanceWebview|TikTok/i], ["linkedin", /LinkedInApp/]];
/** Where a visit came from: the site that linked here, or the app whose own browser this is. */
export function cameFrom(referrer: string, agent: string): string {
  const app = APPS.find(([, r]) => r.test(agent));
  if (app) return app[0];
  if (!referrer) return "direct";
  if (referrer.startsWith("android-app:")) return ["youtube", "instagram", "reddit", "linkedin", "whatsapp", "google"].find((n) => referrer.includes(n))?.replace("whatsapp", "chat") ?? "other";          // android-app://com.google.android.youtube
  const host = URL.canParse(referrer) ? new URL(referrer).hostname : "";
  return SITES.find(([, r]) => r.test(host))?.[0] ?? "other";
}

/** The address as Vercel may see it: no question typed, no login code, no match id, no key. */
export function plainAddress(href: string): string {
  const u = new URL(href);
  return u.origin + u.pathname.replace(/^(\/play\/1v1)\/.+/, "$1");
}

declare global { interface Window { va?: (...a: unknown[]) => void; vaq?: unknown[][] } }
/** Once per page load: this tab's visit, and Vercel's own page counter. */
export function startCounting() {
  if (!real()) return;
  const own = document.referrer.startsWith(location.origin);
  try {
    if (!own && !sessionStorage.getItem("counted")) { sessionStorage.setItem("counted", "1"); send(`visit:${cameFrom(document.referrer, navigator.userAgent)}`); }
  } catch { /* storage blocked: not counted */ }
  if (!import.meta.env.VITE_ON_VERCEL) return;
  window.va ??= (...a) => { (window.vaq ??= []).push(a); };
  window.va("beforeSend", (e: { url: string }) => (new URL(e.url).pathname.startsWith("/numbers") ? null : { ...e, url: plainAddress(e.url) }));
  document.head.append(Object.assign(document.createElement("script"), { src: "/_vercel/insights/script.js", defer: true }));
}
