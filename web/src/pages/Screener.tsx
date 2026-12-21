import { useState } from "react";
import { url, useApi, type Meta, type Screener as S } from "../lib/api";
import { eur, label } from "../lib/format";
import { useShortlist } from "../lib/shortlist";
import DataTable, { downloadCsv } from "../components/DataTable";
import { ErrorBox, Loading } from "../components/Status";

const MODES = [
  ["edge_z", "Edge vs fair band", "Min edge (band half-widths)", 0, 4, 0.1, 1],
  ["surplus_pct", "Surplus %", "Min surplus (%)", 0, 200, 5, 20],
  ["surplus_value_m", "Surplus €M", "Min surplus (€M)", 0, 30, 1, 5],
] as const;
const COLS = ["player", "squad", "league", "pos_clean", "age_clean", "contract_years_left", "actual_value_m",
  "pred_value_low_m", "predicted_value_m", "edge_z", "surplus_value_m", "surplus_pct", "forecast_change_pct"];

export default function Screener() {
  const meta = useApi<Meta>(url("/meta"));
  const sl = useShortlist();
  const [mode, setMode] = useState(0);
  const [f, setF] = useState({ max_age: 24, min_score: 1 as number, min_minutes: 1500, max_value: 150, min_contract: 0,
    only_outside_band: true, only_exact: true, only_rising: false, position: "", league: "" });
  const set = (k: keyof typeof f, v: unknown) => setF((x) => ({ ...x, [k]: v }));
  const [key, , lbl, lo, hi, step] = MODES[mode];
  const res = useApi<S>(url("/screener", { ...f, rank_by: key, max_value: f.max_value < 150 ? f.max_value : null,
    position: f.position ? [f.position] : null, league: f.league ? [f.league] : null, limit: 200 }));

  return (
    <>
      <div className="page-title">
        <div><h1>Arbitrage screener</h1><p>Players whose output outruns their price tag. Edge measures the gap in units of each player's own fair band, so cheap players don't look like bargains just for being cheap.</p></div>
      </div>
      <section className="card">
        <div className="chips" role="radiogroup" aria-label="Rank by">
          {MODES.map((m, i) => (
            <button key={m[0]} type="button" role="radio" aria-checked={i === mode} className={`btn ${i === mode ? "" : "ghost"}`}
                    onClick={() => { setMode(i); set("min_score", m[6]); }}>{m[1]}</button>
          ))}
        </div>
        <div className="filters">
          <label className="field">{lbl}: {f.min_score}<input type="range" min={lo} max={hi} step={step} value={f.min_score} onChange={(e) => set("min_score", +e.target.value)} /></label>
          <label className="field">Max age: {f.max_age}<input type="range" min={17} max={36} value={f.max_age} onChange={(e) => set("max_age", +e.target.value)} /></label>
          <label className="field">Max market value: {f.max_value >= 150 ? "any" : `€${f.max_value}M`}<input type="range" min={1} max={150} value={f.max_value} onChange={(e) => set("max_value", +e.target.value)} /></label>
          <label className="field">Min career minutes: {f.min_minutes}<input type="range" min={1500} max={6000} step={100} value={f.min_minutes} onChange={(e) => set("min_minutes", +e.target.value)} /></label>
          <label className="field">Min contract left: {f.min_contract} yrs<input type="range" min={0} max={5} step={0.5} value={f.min_contract} onChange={(e) => set("min_contract", +e.target.value)} /></label>
          <label className="field">Position
            <select value={f.position} onChange={(e) => set("position", e.target.value)}><option value="">Any</option>{meta.data?.positions.map((p) => <option key={p}>{p}</option>)}</select>
          </label>
          <label className="field">League
            <select value={f.league} onChange={(e) => set("league", e.target.value)}><option value="">Any</option>{meta.data?.leagues.map((p) => <option key={p}>{p}</option>)}</select>
          </label>
        </div>
        <div className="chips" style={{ gap: 18 }}>
          <label className="check"><input type="checkbox" checked={f.only_outside_band} onChange={(e) => set("only_outside_band", e.target.checked)} />Only priced below fair band</label>
          <label className="check"><input type="checkbox" checked={f.only_exact} onChange={(e) => set("only_exact", e.target.checked)} />Only exact Transfermarkt matches</label>
          <label className="check"><input type="checkbox" checked={f.only_rising} onChange={(e) => set("only_rising", e.target.checked)} />Only forecast to rise</label>
        </div>
      </section>

      {res.loading && <Loading what="Screening" />}
      {res.error && <ErrorBox error={res.error} />}
      {res.data && (res.data.matched === 0 ? (
        <div className="notice">No players match. Widen the age range or lower the threshold.</div>
      ) : (
        <>
          <div className="kpis">
            <div className="kpi"><div className="l">Players matched</div><div className="v">{res.data.matched}</div><div className="s">Sorted by {label(res.data.rank_by).toLowerCase()}</div></div>
            <div className="kpi"><div className="l">Combined model edge</div><div className="v">{eur(res.data.combined_edge_m)}</div><div className="s">Value the market is missing</div></div>
            <div className="kpi"><div className="l">Median age</div><div className="v">{res.data.median_age?.toFixed(0) ?? "—"}</div><div className="s">Resale runway</div></div>
          </div>
          <section className="card">
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button type="button" className="btn ghost" onClick={() => downloadCsv(res.data!.rows, COLS, "stattrick_screener.csv")}>Download CSV</button>
              <button type="button" className="btn ghost" onClick={() => sl.add(res.data!.rows.slice(0, 25).map((r) => String(r.player)))}>+ Add top 25 to shortlist</button>
            </div>
            <DataTable rows={res.data.rows} cols={COLS} signed={["surplus_value_m", "surplus_pct", "forecast_change_pct", "edge_z"]} caption="Screener results" />
          </section>
        </>
      ))}
    </>
  );
}
