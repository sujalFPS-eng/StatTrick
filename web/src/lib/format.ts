import { statName, TERMS } from "./glossary";

/** Stats read as "Goals per full match"; statName in glossary.ts gives the name alone. */
export const LABELS: Record<string, string> = {
  min_per_app: "Minutes per game", min: "Minutes since 2021-22", pred_value_low_m: "Fair range from", status_premium_m: "Extra for club and fame",
  forecast_value_m: "Forecast", forecast_change_pct: "Forecast change", contract_years_left: "Contract left today", priced_at: "Priced at",
  age_clean: "Age", pos_clean: "Pos", squad: "Club", league: "League", fit: "Club fit", player: "Player",
};

/** Short names for charts, where the full one doesn't fit. */
export const SHORT: Record<string, string> = { xg_per90: "Expected goals", xag_per90: "Expected assists", sot_per90: "On target", min: "Minutes" };

export const POSITIONS: Record<string, string> = {
  GK: "Goalkeeper", CB: "Centre-back", FULLBACK: "Full-back", CDM: "Defensive midfielder", CM: "Central midfielder",
  CAM: "Attacking midfielder", WINGER: "Winger", ST: "Striker",
};
export const POS_SHORT: Record<string, string> = { GK: "GK", CB: "CB", FULLBACK: "FB", CDM: "DM", CM: "CM", CAM: "AM", WINGER: "W", ST: "ST" };
export const posName = (p: unknown) => POSITIONS[String(p)] ?? String(p ?? "");
/** For prose: "wingers", "full-backs". */
export const posPlural = (p: unknown) => `${posName(p).toLowerCase()}s`;
export const UNITS: Record<string, string> = { GK: "Goalkeeping", DEF: "Defence", MID: "Midfield", ATT: "Attack" };
/** Which unit a position belongs to, same as POS_GROUP in src/common.py. */
export const POS_UNIT: Record<string, string> = { GK: "GK", CB: "DEF", FULLBACK: "DEF", CDM: "MID", CM: "MID", CAM: "MID", WINGER: "ATT", ST: "ATT" };

/** What a column means: on hover in table headers, and spelled out under the table. */
export const HINTS: Record<string, string> = {
  ...Object.fromEntries(Object.entries(TERMS).map(([k, [, text]]) => [k, text])),
  fit: "How well the club suits the player, going by past transfers: 80 means better than 80 of 100 clubs. It looks at style, price level and league.",
  forecast_value_m: "The price we expect next June.", forecast_change_pct: "From today's price to the price we expect next June. Blank when the price has moved too far since the forecast was made.",
};

export const label = (c: string) => LABELS[c] ?? (c.endsWith("_per90") ? `${statName(c)} per full match` : statName(c));
export const short = (c: string) => SHORT[c] ?? (c.endsWith("_per90") ? statName(c) : label(c));
/** "better than 94 of 100 wingers", from a rank out of 100. */
export const beats = (p: number, who: string) => `better than ${Math.min(99, Math.round(p))} of 100 ${who}`;

const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

export function eur(v: unknown): string {
  if (!isNum(v)) return "—";
  if (v === 0) return "€0";
  if (v < 0) return `−${eur(-v)}`;
  if (Math.abs(v) >= 1000) return `€${(v / 1000).toFixed(2)}B`;
  if (Math.abs(v) >= 10) return `€${v.toFixed(0)}M`;
  if (Math.abs(v) >= 1) return `€${v.toFixed(1)}M`;
  return `€${(v * 1000).toFixed(0)}K`;
}
export const pct = (v: unknown, digits = 0) => (isNum(v) ? `${+v.toFixed(digits) === 0 ? "" : v > 0 ? "+" : "−"}${Math.abs(v).toFixed(digits)}%` : "—");
export const num = (v: unknown, digits = 1) => (isNum(v) ? v.toFixed(digits) : "—");
export const int = (v: unknown) => (isNum(v) ? Math.round(v).toLocaleString("en-GB") : "—");
/** eur with a plus sign for gains. */
export const eurSigned = (v: unknown) => (isNum(v) && v > 0 ? `+${eur(v)}` : eur(v));
/** "2026-06-05" -> "June 2026". */
export const monthYear = (d: string | null | undefined) => (d ? new Date(d).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }) : "");
/** "2026-2027" -> "2026-27". */
export const season = (s: unknown) => String(s ?? "").replace(/^(\d{4})-\d{2}(\d{2})$/, "$1-$2");
export const years = (v: unknown) => (isNum(v) ? `${v.toFixed(1)} yrs` : "—");

/** Format any table cell by its column name. */
export function cell(col: string, v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (col.endsWith("_m")) return eur(v);
  if (col.endsWith("_pct")) return pct(v);
  if (col === "contract_years_left") return years(v);
  if (col === "age_clean") return isNum(v) ? String(Math.floor(v)) : "—";      // 24.6 is still 24
  if (col === "min") return int(v);
  if (col === "similarity") return isNum(v) ? `${v.toFixed(0)}%` : "—";
  if (col === "fit") return isNum(v) ? v.toFixed(0) : "—";
  if (col.endsWith("_per90") || col === "edge_z") return num(v, 2);
  return String(v);
}
export const isNumericCol = (c: string) =>
  c.endsWith("_m") || c.endsWith("_pct") || c.endsWith("_per90") ||
  ["age_clean", "min", "contract_years_left", "edge_z", "similarity", "fit"].includes(c);
