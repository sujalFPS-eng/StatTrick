import { useEffect, useState } from "react";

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
  profiled_clubs: string[];
  stat_columns: string[];
  llm?: boolean;
}
export interface SearchHit { player: string; squad: string; league: string; pos_clean: string; age_clean: Num; actual_value_m: Num; active_now: boolean }
export interface Profile {
  player: string; squad: string; league: string; pos_clean: string; age_clean: Num; min: Num;
  contract_years_left: Num; last_season: string | null; active_now: boolean;
  actual_value_m: Num; predicted_value_m: Num; pred_value_low_m: Num; pred_value_high_m: Num;
  surplus_value_m: Num; surplus_pct: Num; status_premium_m: Num; edge_z: Num; outside_band: Num;
  forecast_value_m: Num; forecast_change_pct: Num; forecast_low_m: Num; forecast_high_m: Num;
  forecast_base_value_m: Num; forecast_base_date: string | null;
}
export interface PlayerDetail {
  profile: Profile;
  stats: { stat: string; value: Num; percentile: Num }[];
  radar: { stat: string; percentile: Num }[];
  current_season: string | null;
}
export interface StatPair { stat: string; target: number; clone: number }
export interface Clone {
  player: string; squad: string; pos_clean: string; age_clean: Num; similarity: Num; confidence: Num;
  coverage: Num; stability: Num; actual_value_m: Num; predicted_value_m: Num; surplus_value_m: Num;
  alike: StatPair[]; differ: StatPair[];
}
export interface Fit { fit_score: Num; archetype: string; tier: string; target_squad: string; position_group?: string }
export interface ValueHistory { points: { date: string; value_m: Num }[]; forecast: Record<string, Num | string> }
export interface Screener { rank_by: string; matched: number; combined_edge_m: number; median_age: Num; rows: Row[] }
export interface Replace { club: string; max_value: number; rank_by?: string; rows: Row[] }
export interface Compare {
  basis_position: string;
  players: Row[];
  radar: { stats: string[]; percentiles: Record<string, number[]>; dropped: string[] };
}
export interface Gap {
  pos_group: string; metric: string; gap: number; club_value: number; peer_mean: number;
  archetype: string | null; unit: string; candidates: Row[];
}
export interface Gaps { club: string; status: "ok" | "no_gaps" | "no_profile"; gaps: Gap[]; smallest_surplus?: { pos_group: string; metric: string; sd: number } }
export interface Team {
  club: string;
  summary: { players: number; players_in_db: number; market_value_m: number; performance_value_m: number; median_age: Num;
    contracts_ending_within_year: number; contracts_unknown: number; above_band: number; below_band: number };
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

const cache = new Map<string, Promise<unknown>>();

export async function getJson<T>(u: string): Promise<T> {
  if (!cache.has(u)) {
    const p = fetch(u).then(async (r) => {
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

export interface Loadable<T> { data: T | null; error: string | null; loading: boolean }

/** Fetch a URL (null = don't fetch yet). Responses are cached for the session. */
export function useApi<T>(u: string | null): Loadable<T> {
  const [state, setState] = useState<Loadable<T>>({ data: null, error: null, loading: !!u });
  useEffect(() => {
    if (!u) { setState({ data: null, error: null, loading: false }); return; }
    let live = true;
    setState((s) => ({ data: s.data, error: null, loading: true }));
    getJson<T>(u)
      .then((data) => live && setState({ data, error: null, loading: false }))
      .catch((e: Error) => live && setState({ data: null, error: e.message, loading: false }));
    return () => { live = false; };
  }, [u]);
  return state;
}

export async function postJson<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${API_URL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) {
    const b = await r.json().catch(() => ({}));
    throw new Error((b as { detail?: string }).detail || `Request failed (${r.status})`);
  }
  return r.json() as Promise<T>;
}

export type ChartType = "bar" | "radar" | "percentile" | "scatter" | "line";
export interface StudioSpec { players: string[]; stats: string[]; chart: ChartType; notes: string[]; source: "rules" | "gemini" }
export interface StudioData {
  chart: ChartType; players: string[]; stats: string[];
  rows?: { player: string; squad: string; pos_clean: string; values: Record<string, number | null>; percentiles: Record<string, number | null> }[];
  basis_position?: string;
  points?: { player: string; squad: string; pos_clean: string; x: number; y: number }[];
  positions?: string[];
  series?: { player: string; points: { season: string; value: number | null }[] }[];
}
export interface NewsItem { title: string; link: string; source: string; published: string | null; summary: string; players?: string[] }
export interface NewsFeed { items: NewsItem[]; sources: string[] }
export interface Roundup {
  available: boolean; error?: string;
  sentences: { text: string; cites: number[] }[];
  sources: { n: number; title: string; link: string; source: string; published: string | null }[];
}
