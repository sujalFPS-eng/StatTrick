/** The last few players opened in this browser, newest first. */
const KEY = "stattrick.recent", KEEP = 6;
export function recentPlayers(): string[] {
  try { const v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v.filter((x) => typeof x === "string") : []; } catch { return []; }
}
export function rememberPlayer(p: string) {
  try { localStorage.setItem(KEY, JSON.stringify([p, ...recentPlayers().filter((x) => x !== p)].slice(0, KEEP))); } catch { /* private mode */ }
}
