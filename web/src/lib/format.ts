export const LABELS: Record<string, string> = {
  gls_per90: "Goals / 90", ast_per90: "Assists / 90", xg_per90: "xG / 90", xag_per90: "xA / 90",
  sh_per90: "Shots / 90", sot_per90: "Shots on target / 90", prgc_per90: "Prog. carries / 90",
  prgp_per90: "Prog. passes / 90", tkl_per90: "Tackles / 90", int_per90: "Interceptions / 90",
  clr_per90: "Clearances / 90", blk_per90: "Blocks / 90", aer_won_per90: "Aerials won / 90",
  saves_per90: "Saves / 90", psxg_net_per90: "PSxG net / 90", min_per_app: "Minutes per app",
  min: "Minutes", actual_value_m: "Market value", predicted_value_m: "Performance value",
  pred_value_low_m: "Fair band floor", status_premium_m: "Status premium", forecast_value_m: "12-mo forecast",
  forecast_change_pct: "Forecast change", surplus_value_m: "Surplus", surplus_pct: "Surplus %",
  contract_years_left: "Contract", age_clean: "Age", pos_clean: "Pos", squad: "Club", league: "League",
  edge_z: "Edge", similarity: "Similarity", fit: "Club fit", player: "Player",
};

/** Short names for radar and tile labels. */
export const SHORT: Record<string, string> = {
  gls_per90: "Goals", ast_per90: "Assists", xg_per90: "xG", xag_per90: "xA", sh_per90: "Shots",
  sot_per90: "On target", prgc_per90: "Carries", prgp_per90: "Prog. passes", tkl_per90: "Tackles",
  int_per90: "Interceptions", clr_per90: "Clearances", blk_per90: "Blocks", aer_won_per90: "Aerials",
  saves_per90: "Saves", psxg_net_per90: "Shot-stopping",
};

export const POSITIONS: Record<string, string> = {
  GK: "Goalkeeper", CB: "Centre-back", FULLBACK: "Full-back", CDM: "Defensive mid", CM: "Central mid",
  CAM: "Attacking mid", WINGER: "Winger", ST: "Striker",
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
export const pct = (v: unknown, digits = 0) => (isNum(v) ? `${v > 0 ? "+" : ""}${v.toFixed(digits)}%` : "—");
export const num = (v: unknown, digits = 1) => (isNum(v) ? v.toFixed(digits) : "—");
export const int = (v: unknown) => (isNum(v) ? Math.round(v).toLocaleString("en-GB") : "—");
export const years = (v: unknown) => (isNum(v) ? `${v.toFixed(1)} yrs` : "—");

/** Format any table cell by its column name. */
export function cell(col: string, v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (col.endsWith("_m")) return eur(v);
  if (col.endsWith("_pct")) return pct(v);
  if (col === "contract_years_left") return years(v);
  if (col === "age_clean") return isNum(v) ? v.toFixed(0) : "—";
  if (col === "min") return int(v);
  if (col === "similarity") return isNum(v) ? `${v.toFixed(0)}%` : "—";
  if (col === "fit") return isNum(v) ? v.toFixed(0) : "—";
  if (col.endsWith("_per90") || col === "edge_z") return num(v, 2);
  return String(v);
}
export const isNumericCol = (c: string) =>
  c.endsWith("_m") || c.endsWith("_pct") || c.endsWith("_per90") ||
  ["age_clean", "min", "contract_years_left", "edge_z", "similarity", "fit"].includes(c);
