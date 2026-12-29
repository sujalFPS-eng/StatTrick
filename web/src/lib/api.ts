import { useCallback, useEffect, useState } from "react";
import { CACHED_MS, fetchFor, START_MS } from "./timed";

export const API_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") || "http://localhost:8000";

export type Num = number | null;
export type Row = Record<string, string | number | boolean | null>;

export interface Meta {
  players: number;
  current_season: string | null;
  built_on: string | null;
  leagues: string[];
  positions: string[];
  clubs: string[];
  /** Other ways to write each club's name, for searches. */
  club_aliases?: Record<string, string[]>;
  profiled_clubs: string[];
  stat_columns: string[];
  llm?: boolean;
  /** Games the season stats cover at most; null without race data. */
  stats_rounds: Num;
  /** Where the match data starts, "2021-2022". */
  stats_since?: string | null; contracts_as_of?: string | null; forecast_for?: string | null;
  /** ISO date of the newest market value. */
  values_as_of: string | null;
}
export interface SearchHit { player: string; squad: string; league: string; pos_clean: string; age_clean: Num; actual_value_m: Num; active_now: boolean }
export interface Profile {
  player: string; squad: string; league: string; pos_clean: string; age_clean: Num; min: Num;
  contract_years_left: Num; last_season: string | null; active_now: boolean;
  actual_value_m: Num; predicted_value_m: Num; pred_value_low_m: Num; pred_value_high_m: Num;
  surplus_value_m: Num; surplus_pct: Num; status_premium_m: Num; edge_z: Num; outside_band: Num;
  forecast_value_m: Num; forecast_change_pct: Num; forecast_low_m: Num; forecast_high_m: Num;
  forecast_base_value_m: Num; forecast_base_date: string | null; forecast_for?: string | null;
  /** The club the price was set at, for a player who has moved since; null for everyone else. Compare, club, gap, screener and replace rows carry it too. */
  priced_at?: string | null; left_club?: string | null;
}
export type Why = Record<"base" | "age" | "output" | "experience" | "league" | "position" | "coverage", number>;
export interface PlayerDetail {
  profile: Profile;
  /** key: the position is about this. team: a low number his team's way of playing explains. */
  stats: { stat: string; value: Num; percentile: Num; key?: boolean; team?: boolean }[];
  radar: { stat: string; percentile: Num }[];
  /** The model's log contributions: expm1 of their sum is predicted_value_m. */
  why: Why | null; range_share?: Num;
  current_season: string | null;
  /** League games of the season under way; null without one. saves and clean_sheets for goalkeepers only. */
  this_season?: { season: string; clubs: number; games: number; goals: Num; assists: Num; saves?: Num; clean_sheets?: Num } | null;
  /** The newest move we know of and what was paid. */
  last_transfer?: { date: string; from_club: string; to_club: string; kind: "fee" | "free" | "loan" | "undisclosed"; fee_m: Num } | null;
  /** Minutes behind the detailed stats (carries, tackles, aerials…); under 450 they are left blank. */
  detail_minutes?: Num; detail_min_required?: number;
  /** Under 1,500 league minutes: everything about the player is an early read. */
  few_minutes?: boolean;
}
export interface StatPair { stat: string; target: number; clone: number }
export interface Clone {
  player: string; squad: string; pos_clean: string; age_clean: Num; similarity: Num; confidence: Num;
  coverage: Num; stability: Num; actual_value_m: Num; predicted_value_m: Num; surplus_value_m: Num; priced_at?: string | null;
  alike: StatPair[]; differ: StatPair[];
}
export interface Fit { fit_score: Num; archetype: string; tier: string; target_squad: string; position_group?: string; reasons?: string[]; best_clubs?: string[];
  /** The two teams' ways of playing; close: out of 100 clubs, how many are less like home than this one. */
  play?: { home: string; club: string; close: number; home_words: string[]; club_words: string[] } | null }
export interface ValueHistory { points: { date: string; value_m: Num }[]; forecast: Record<string, Num | string> }
export interface Screener { rank_by: string; matched: number; /** Matches priced at another club, listed or not. */ moved?: number; combined_edge_m: number; median_age: Num; rows: Row[] }
export interface Replace { club: string; max_value: number; rank_by?: string; /** The target has too few detailed minutes for a reliable match. */ thin?: boolean; rows: Row[] }
export interface Compare {
  basis_position: string;
  /** false for a goalkeeper beside an outfield player. */
  comparable?: boolean;
  players: Row[];
  radar: { stats: string[]; percentiles: Record<string, number[]>; dropped: string[] };
  /** Every per-90 stat, each player against the first player's position; null = not recorded or not comparable. */
  percentiles_all: Record<string, Record<string, Num>>;
}
export interface Gap {
  pos_group: string; metric: string; gap: number; club_value: number; peer_mean: number;
  archetype: string | null; unit: string; candidates: Row[];
}
/** gap: standard deviations below target (negative = above it). */
export interface GapMetric { pos_group: "GK" | "DEF" | "MID" | "ATT"; metric: string; gap: number; club_z: number; target_z: number; club_value: number; peer_mean: number }
export interface Gaps { club: string; /** Under 11 players in the data: no verdict on the squad. */ thin?: boolean; players?: number; basis_note?: string | null; status: "ok" | "no_gaps" | "no_profile" | "thin"; gaps: Gap[]; metrics: GapMetric[]; smallest_surplus?: { pos_group: string; metric: string; sd: number } }
export interface Team {
  club: string;
  thin?: boolean;
  summary: { players: number; players_in_db: number; market_value_m: number; performance_value_m: number; median_age: Num;
    contracts_ending_within_year: number; contracts_unknown: number; above_band: number; below_band: number; unpriced?: number;
    /** Our estimate as a share of the market price, here and at the clubs that cost about as much. */
    price_level?: { clubs: number; usual_share: number; share: number; difference_m: number } | null };
  rows: Row[];
}

type Query = Record<string, string | number | boolean | string[] | null | undefined>;

export function url(path: string, q: Query = {}): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) {
    if (v === null || v === undefined || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => p.append(k, x));
    else p.append(k, String(v));
  }
  const qs = p.toString();
  return `${API_URL}${path}${qs ? `?${qs}` : ""}`;
}

export const enc = encodeURIComponent;

/** On Vercel, /data/* is the API behind Vercel's cache (vercel.json), which answers at once even while the API is slow or
 *  restarting. The API itself is asked when that fails, and always for /game, which is never cached. */
async function get(u: string): Promise<Response> {
  if (import.meta.env.VITE_ON_VERCEL && u.startsWith(API_URL) && !u.startsWith(`${API_URL}/game`)) {
    const r = await fetchFor(CACHED_MS, `/data${u.slice(API_URL.length)}`).catch(() => null);
    if (r?.ok && r.headers.get("content-type")?.includes("json")) return r;
  }
  return fetchFor(START_MS, u);
}

const cache = new Map<string, Promise<unknown>>();

export async function getJson<T>(u: string): Promise<T> {
  if (!cache.has(u)) {
    const p = get(u).then(async (r) => {
      if (!r.ok) {
        const body = await r.json().catch(() => ({}));
        throw new Error((body as { detail?: string }).detail || `Request failed (${r.status})`);
      }
      return r.json();
    });
    p.catch(() => cache.delete(u));       // don't keep failures: the next visit retries
    cache.set(u, p);
  }
  return cache.get(u) as Promise<T>;
}

export interface Loadable<T> { data: T | null; error: string | null; loading: boolean; retry: () => void }

/** Fetch a URL (null = don't fetch yet). Responses are cached for the session. While a new URL loads, `data`
 *  stays on the last answer: draw from data (dimmed with <Busy>), and show a Skeleton only when there is none. */
export function useApi<T>(u: string | null): Loadable<T> {
  const [state, setState] = useState<{ data: T | null; error: string | null; at: string | null }>({ data: null, error: null, at: null });
  const [tries, setTries] = useState(0);
  const retry = useCallback(() => { setState((s) => ({ ...s, error: null, at: null })); setTries((n) => n + 1); }, []);
  useEffect(() => {
    if (!u) { setState({ data: null, error: null, at: null }); return; }
    let live = true;
    getJson<T>(u)
      .then((data) => live && setState({ data, error: null, at: u }))
      .catch((e: Error) => live && setState({ data: null, error: e.message, at: u }));
    return () => { live = false; };
  }, [u, tries]);
  // true from the very render in which the URL changes: `data` is then still the last answer
  const loading = !!u && state.at !== u;
  return { data: state.data, error: loading ? null : state.error, loading, retry };
}

/** The value once it has stopped changing for `ms`: keeps a dragged slider from sending a request per step. */
export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => { const id = setTimeout(() => setV(value), ms); return () => clearTimeout(id); }, [value, ms]);
  return v;
}

export async function postJson<T>(path: string, body: unknown): Promise<T> {
  const r = await fetchFor(START_MS, `${API_URL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) {
    const b = await r.json().catch(() => ({}));
    throw new Error((b as { detail?: string }).detail || `Request failed (${r.status})`);
  }
  return r.json() as Promise<T>;
}

export type ChartType = "bar" | "radar" | "percentile" | "scatter" | "line" | "pizza" | "swarm" | "butterfly" | "value" | "top";
export interface StudioSpec { players: string[]; stats: string[]; chart: ChartType; notes: string[]; source: "rules" | "gemini";
  /** Names the parser wasn't sure about, with the players it could be. */
  suggestions?: { typed: string; options: string[]; picked: string | null }[];
  top?: TopSpec | null;
  /** Two stats against each other for everyone there, with no player picked out. */
  field?: FieldSpec | null;
  /** Pages that answer the question better than a chart. */
  go?: { to: string; label: string }[];
}
export interface FieldSpec { league: string | null; club: string | null; position: string[] }
export interface TopSpec { stat: string; basis: "season" | "per90"; limit: number; position: string[]; league: string | null; club: string | null; under_age: number | null;
  /** "2023-2024"; without one, the season under way. */
  season?: string | null;
  competition?: "ucl" | null;
  country?: string | null; born_from?: number | null; born_to?: number | null; over_age?: number | null;
  /** Market price in millions of euros. */
  max_value?: number | null; min_value?: number | null;
  /** The year the contract ends. */
  contract?: number | null; /** Full-backs and wingers. */ side?: "Left" | "Right" | null;
  /** "asc" ranks from the lowest up: cheapest, youngest, fewest. */
  order?: "asc" | "desc" }
export interface StudioData {
  /** May differ from the chart asked for when the player count didn't suit it; `notes` says so. */
  chart: ChartType; players: string[]; stats: string[]; notes: string[];
  rows?: { player: string; squad: string; pos_clean: string; values: Record<string, number | null>; percentiles: Record<string, number | null> }[];
  /** false when a goalkeeper stands beside an outfield player: no percentiles then. */
  comparable?: boolean;
  basis_position?: string;
  /** scatter: x and y. swarm: x only. */
  points?: { player: string; squad: string; pos_clean: string; x: number; y?: number }[];
  positions?: string[];
  /** A scatter of everyone, no player picked: who they are ("strikers in La Liga") and the fewest minutes to be on it. */
  scope?: string; min_minutes?: number;
  /** line: points carry `season`. value: points carry `date`. */
  series?: { player: string; points: { season?: string; date?: string; value: number | null }[] }[];
}
/** chart=top: one ranked list. `title` is its finding. */
export interface TopData {
  chart: "top"; players: string[]; stats: string[]; title: string; stat_label: string; source?: string | null; basis: "season" | "per90"; notes: string[];
  /** The seasons this stat is recorded in, newest first. Empty for stats that have no season totals. */
  seasons?: string[];
  rows: { player: string; squad: string; league: string | null; pos_clean: string | null; value: number; minutes?: Num; linked: boolean }[];
}
export interface NewsItem { title: string; link: string; source: string; published: string | null; summary: string; players?: string[] }
export interface NewsFeed { items: NewsItem[]; sources: string[] }
export interface Roundup {
  available: boolean; error?: string;
  sentences: { text: string; cites: number[] }[];
  sources: { n: number; title: string; link: string; source: string; published: string | null }[];
}

export type StoryKind = "underpriced_u23" | "big_price_gap" | "hot" | "cold" | "clone" | "club_premium" | "riser" | "faller" | "young_league" | "oldest_squad" | "youngest_squad";
export type StoryChartData =
  | { type: "dumbbell"; rows: { name: string; sub?: string | null; a: number; b: number; low?: Num; high?: Num }[]; a_label: string; b_label: string }
  | { type: "scatter"; points: { name: string; sub?: string | null; x: number; y: number }[]; highlight: string[]; diagonal: boolean; x_label: string; y_label: string }
  | { type: "butterfly"; left: string; right: string; rows: { stat: string; l: Num; r: Num; lv: Num; rv: Num }[]; basis_position?: string }
  | { type: "value"; series: { player: string; points: { date: string; value: number }[]; forecast?: { date: string; value: number; low: Num; high: Num } | null }[] }
  | { type: "bars"; rows: { name: string; value: number }[]; highlight: string[]; value_label: string }
  | { type: "swarm"; points: { player: string; squad?: string | null; x: number; size?: Num }[]; picked: string[]; x_label?: string; stat?: string };
export interface Story {
  id: string; kind: StoryKind; hook: string; detail: string; players: string[]; club: string | null;
  chart: StoryChartData; link: string; caveat: string | null;
  /** ISO date for price stories, "2026-2027, up to 11 games" for season ones. */
  as_of: string | null;
}
export interface Stories { stories: Story[]; season: string | null; stats_rounds: Num; values_as_of: string | null }
