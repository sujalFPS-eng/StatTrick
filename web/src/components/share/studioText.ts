import type { StudioData } from "../../lib/api";
import { beats, eur, label, monthYear, posPlural, season } from "../../lib/format";
import { NEW_PRICES, PRICE_NOTE } from "../../lib/flags";
import { lower } from "../charts/geometry";
import { ordinal } from "../charts/shared";
import { ENOUGH, NOUN } from "../pages/bits";

const noun = (s: string) => NOUN[s] ?? lower(label(s));
const list = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
/** The pool in words: "wingers and strikers". */
export const poolOf = (d: StudioData) => list((d.positions ?? []).map(posPlural));
const rate = (s: string, v: number) => (s.endsWith("_m") ? eur(v) : s.endsWith("_per90") ? v.toFixed(2) : String(Math.round(v)));

/** The chart in one sentence, from its own numbers. Doubles as the hook of a video, so it says nothing the chart doesn't show. */
export function headline(d: StudioData): string {
  const [a, b] = d.players, s = d.stats[0], rows = d.rows ?? [];
  if (rows.length === 1 && d.chart !== "bar" && d.stats.length > 1) {
    const top = d.stats.filter((x) => rows[0].percentiles[x] != null).sort((x, y) => rows[0].percentiles[y]! - rows[0].percentiles[x]!)[0];
    if (top) return `${a}'s biggest strength is ${noun(top)}: ${beats(rows[0].percentiles[top]!, posPlural(d.basis_position ?? rows[0].pos_clean))}.`;
  }
  if (d.chart === "swarm" || d.chart === "scatter") {
    const pts = d.points ?? [], at = (p: string, k: "x" | "y") => { const v = pts.find((q) => q.player === p)?.[k]; return v === undefined ? null : 1 + pts.filter((q) => q[k]! > v).length; };
    if (d.chart === "swarm") {
      const best = d.players.filter((p) => at(p, "x")).sort((x, y) => at(x, "x")! - at(y, "x")!)[0];
      if (best) return `${best} ranks ${ordinal(at(best, "x")!)} of ${pts.length} ${poolOf(d)} for ${noun(s)}${s.endsWith("_per90") ? " per full match" : ""}.`;
    } else if (d.scope && pts.length && d.stats[1]) {
      const most = (k: "x" | "y") => pts.reduce((m, q) => (q[k]! > m[k]! ? q : m)).player, x = most("x"), y = most("y"), per = d.stats.every((q) => q.endsWith("_per90")) ? " per full match" : "";
      return x === y ? `${x} has the most ${noun(s)} and the most ${noun(d.stats[1])}${per} of all ${d.scope}.` : `Most ${noun(s)} among ${d.scope}: ${x}. Most ${noun(d.stats[1])}: ${y}.`;
    } else if (at(a, "x") && d.stats[1]) return `${a} ranks ${ordinal(at(a, "x")!)} for ${noun(s)} and ${ordinal(at(a, "y")!)} for ${noun(d.stats[1])} among ${pts.length} ${poolOf(d)}.`;
  }
  if (d.chart === "value" || d.chart === "line") {
    const got = (d.series ?? []).map((x) => ({ name: x.player, pts: x.points.filter((p) => p.value !== null) })).filter((x) => x.pts.length > 1);
    const show = (v: number) => (d.chart === "value" ? eur(v) : v.toFixed(2)), when = (p: { season?: string; date?: string }) => (p.date ? monthYear(p.date) : season(p.season));
    if (got.length === 1) {
      const { name, pts: all } = got[0], recent = all.filter((p) => p.date && p.date >= NEW_PRICES), pts = recent.length > 1 ? recent : all, p0 = pts[0], p1 = pts[pts.length - 1], top = pts.reduce((m, p) => (p.value! > m.value! ? p : m)), its = d.chart === "value" ? "market price" : `${noun(s)} per full match`;
      if (top.value! > p1.value!) return `${name}'s ${its} peaked at ${show(top.value!)} in ${when(top)}. In ${when(p1)}: ${show(p1.value!)}.`;
      return `${name}'s ${its}: ${show(p0.value!)} in ${when(p0)}, ${show(p1.value!)} in ${when(p1)}.`;
    }
    if (got.length) {
      const last = got.map((x) => ({ name: x.name, p: x.pts[x.pts.length - 1] })).sort((x, y) => y.p.value! - x.p.value!);
      return d.chart === "value" ? `Market prices in ${when(last[0].p)}: ${list(last.map((x) => `${x.name} ${show(x.p.value!)}`))}.` : `${list(last.map((x) => x.name))}: ${noun(s)} per full match, season by season.`;
    }
  }
  if (rows.length === 1 && d.stats.length === 1 && rows[0].values[s] != null) return `${a}: ${rate(s, rows[0].values[s]!)} ${noun(s)}${s.endsWith("_per90") ? " per full match" : ""}.`;
  if (rows.length > 1 && d.comparable === false) return `${list(d.players)}: different jobs, so no overall winner.`;
  if (rows.length > 1) {
    const raw = d.chart === "bar", val = (r: (typeof rows)[number], x: string) => (raw ? r.values : r.percentiles)[x];
    const both = d.stats.filter((x) => rows.every((r) => val(r, x) != null)), lead = rows.map((r) => both.filter((x) => rows.every((q) => q === r || val(r, x)! > val(q, x)!)).length);
    if (both.length === 1 && raw) return `${list([...rows].sort((x, y) => val(y, s)! - val(x, s)!).map((r) => `${r.player} ${rate(both[0], val(r, both[0])!)}`))}: ${noun(both[0])}${both[0].endsWith("_per90") ? " per full match" : ""}.`;
    if (both.length < ENOUGH && d.stats.length >= ENOUGH) return `${list(d.players)}: too little is recorded for both to say who is better.`;
    const top = Math.max(...lead), i = lead.indexOf(top);
    if (both.length && lead.filter((n) => n === top).length === 1) return `${rows[i].player} is ahead of ${list(rows.filter((_, k) => k !== i).map((r) => r.player))} on ${top} of ${both.length} stats.`;
    if (both.length && rows.length === 2) return `${a} and ${b} are level: ${top} of ${both.length} stats each.`;
  }
  return `${list(d.players)} on ${list([...d.stats.slice(0, 3).map(noun), ...(d.stats.length > 3 ? ["more"] : [])])}.`;
}

/** How to read each kind of chart, for somebody who has never seen one. */
export const READING: Partial<Record<StudioData["chart"], string>> = {
  pizza: "Each slice is one stat, and a longer slice is better. The dashed ring is the middle player in that position.",
  butterfly: "Each row is one stat, and the longer bar wins the row.",
  radar: "Each corner is one stat. The further out the line goes, the better the player is at it.",
  percentile: "A longer bar means the player beats more of the others in their position.",
  swarm: "Every dot is one player. The further right, the more they do it.",
  scatter: "Every dot is one player. The best at both stats are in the top right corner.",
  line: "Follow the line from left to right to see if the player is getting better or worse.",
};

/** What the marks mean, in one line under the headline. */
export function explain(d: StudioData): string {
  switch (d.chart) {
    case "pizza": case "butterfly": case "radar": return `Scores out of 100 against other ${posPlural(d.basis_position)}: 90 means better than 90 of them. Recent seasons count more.`;
    case "percentile": return "Scores out of 100 against players in the same position: 90 means better than 90 of them. Recent seasons count more.";
    case "swarm": return `Every dot is one of the ${poolOf(d)} who have played this season and at least 450 minutes (five full matches) in our data. Recent seasons count more.`;
    case "scatter": if (d.scope) return `Every dot is one of the ${d.points?.length ?? 0} ${d.scope} who have played this season and at least ${d.min_minutes} minutes (ten full matches) in our data. Recent seasons count more.`;
      return `Every dot is one of the ${poolOf(d)} who have played this season and at least 450 minutes (five full matches) in our data. Recent seasons count more.`;
    case "line": return "One point per season. A gap means the stat wasn't recorded.";
    case "value": return `What FotMob and Transfermarkt thought each player would sell for, averaged, at each update.${(d.series ?? []).some((x) => x.points.some((p) => p.date && p.date < NEW_PRICES)) ? ` ${PRICE_NOTE}` : ""}`;
    default: return "Each stat has its own scale. Numbers are per full match over the last six seasons, and recent seasons count more.";
  }
}
