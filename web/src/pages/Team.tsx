import { useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { enc, url, useApi, type Meta, type Team as T } from "../lib/api";
import { eur } from "../lib/format";
import { ValueScatter, type Dot } from "../components/charts";
import DataTable, { downloadCsv } from "../components/DataTable";
import { ErrorBox, Loading } from "../components/Status";

const COLS = ["player", "pos_clean", "age_clean", "min", "contract_years_left", "actual_value_m", "predicted_value_m", "status_premium_m", "edge_z", "forecast_value_m", "forecast_change_pct"];

export default function Team() {
  const { club } = useParams();
  const nav = useNavigate();
  const meta = useApi<Meta>(url("/meta"));
  const [active, setActive] = useState(true);
  const res = useApi<T>(club ? url(`/clubs/${enc(club)}`, { active_only: active }) : null);
  if (!club) return <Navigate to="/team/Arsenal" replace />;
  const s = res.data?.summary;
  const dots: Dot[] = (res.data?.rows ?? [])
    .filter((r) => typeof r.actual_value_m === "number" && typeof r.predicted_value_m === "number")
    .map((r) => ({ name: String(r.player), x: r.predicted_value_m as number, y: r.actual_value_m as number, group: ((r.outside_band as number) ?? 0) as -1 | 0 | 1 }));

  return (
    <>
      <div className="page-title">
        <div><h1>{club}</h1><p>The squad priced three ways: market, model, and 12-month forecast.</p></div>
        <div className="filters" style={{ minWidth: 300 }}>
          <label className="field">Club<select value={club} onChange={(e) => nav(`/team/${enc(e.target.value)}`)}>{(meta.data?.clubs ?? [club]).map((c) => <option key={c}>{c}</option>)}</select></label>
          <label className="check"><input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />Minutes this season only</label>
        </div>
      </div>
      {res.loading && <Loading />}
      {res.error && <ErrorBox error={res.error} />}
      {s && res.data && (
        <>
          <div className="kpis">
            <div className="kpi"><div className="l">Players</div><div className="v">{s.players}</div><div className="s">of {s.players_in_db} in the database</div></div>
            <div className="kpi"><div className="l">Squad market value</div><div className="v">{eur(s.market_value_m)}</div><div className="s">Transfermarkt</div></div>
            <div className="kpi"><div className="l">Performance value</div><div className="v">{eur(s.performance_value_m)}</div><div className="s">{s.market_value_m > 0 ? `${((s.performance_value_m / s.market_value_m - 1) * 100).toFixed(0)}% vs market` : ""}</div></div>
            <div className="kpi"><div className="l">Median age</div><div className="v">{s.median_age?.toFixed(1) ?? "—"}</div></div>
            <div className="kpi"><div className="l">Contracts ending ≤ 1 yr</div><div className="v">{s.contracts_ending_within_year}</div><div className="s">{s.contracts_unknown} unknown</div></div>
          </div>
          <section className="card">
            <h2>Market value against performance value</h2>
            <ValueScatter dots={dots} onPick={(p) => nav(`/player/${enc(p)}`)} />
            <div className="small muted">Above the dotted line the market pays more than the output justifies; below it, less. {s.above_band} above their fair band, {s.below_band} below it.</div>
          </section>
          <section className="card">
            <div><button type="button" className="btn ghost" onClick={() => downloadCsv(res.data!.rows, COLS, `stattrick_team_${club}.csv`)}>Download CSV</button></div>
            <DataTable rows={res.data.rows} cols={COLS} signed={["status_premium_m", "edge_z", "forecast_change_pct"]} caption={`${club} squad`} />
          </section>
        </>
      )}
    </>
  );
}
