export const LABELS: Record<string, string> = {
  gls_per90: "Goals / 90", ast_per90: "Assists / 90", xg_per90: "xG / 90", xag_per90: "xA / 90",
  sh_per90: "Shots / 90", sot_per90: "Shots on target / 90", prgc_per90: "Prog. carries / 90",
  prgp_per90: "Prog. passes / 90", tkl_per90: "Tackles / 90", int_per90: "Interceptions / 90",
  clr_per90: "Clearances / 90", blk_per90: "Shots blocked / 90", aer_won_per90: "Aerials won / 90",
  saves_per90: "Saves / 90", psxg_net_per90: "Goals prevented / 90", min_per_app: "Minutes per app",
  min: "Minutes since 2021-22", actual_value_m: "Market price", predicted_value_m: "Model price",
  pred_value_low_m: "Fair range from", status_premium_m: "Status premium", forecast_value_m: "Forecast",
  forecast_change_pct: "Forecast change", surplus_value_m: "Surplus", surplus_pct: "Surplus %",
  contract_years_left: "Contract left today", priced_at: "Priced at", age_clean: "Age", pos_clean: "Pos", squad: "Club", league: "League",
  edge_z: "Gap score", similarity: "Similarity", fit: "Club fit", player: "Player",
};

/** Short names for radar and tile labels. */
export const SHORT: Record<string, string> = {
  gls_per90: "Goals", ast_per90: "Assists", xg_per90: "xG", xag_per90: "xA", sh_per90: "Shots",
  sot_per90: "On target", prgc_per90: "Carries", prgp_per90: "Prog. passes", tkl_per90: "Tackles",
  int_per90: "Interceptions", clr_per90: "Clearances", blk_per90: "Shots blocked", aer_won_per90: "Aerials",
  saves_per90: "Saves", psxg_net_per90: "Goals prevented", min: "Minutes",
};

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

/** What a column means, shown on hover in table headers. */
export const HINTS: Record<string, string> = {
  edge_z: "The gap between model price and market price, measured in half-widths of that player's fair range. Plus = the model says more than the market. Around 1 either way is the edge of the range, a little less or more when the range is lopsided.",
  surplus_value_m: "Model price minus market price.", surplus_pct: "Model price minus market price, as a share of the market price.",
  predicted_value_m: "What the model thinks the player's age, minutes, output and league are worth.",
  pred_value_low_m: "The bottom of the range the model calls fair.", status_premium_m: "What club, caps and contract add to the price on top of output.",
  similarity: "How alike the playing style is. Not a measure of quality.", fit: "How well the player's style suits the club's unit, 1 to 99.",
  min: "League minutes since 2021-22, where our data starts.",
  forecast_value_m: "The price we expect next June.", forecast_change_pct: "From today's price to the price we expect next June. Blank when the price has moved too far since the forecast was made.",
  contract_years_left: "Years left today, from contracts recorded at the last price update. Deals signed since aren't in it.",
};

export const label = (c: string) => LABELS[c] ?? c.replace(/_/g, " ");
export const short = (c: string) => SHORT[c] ?? label(c);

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
