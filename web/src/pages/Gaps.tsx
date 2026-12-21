import { useState } from "react";
import { url, useApi, type Gaps as G, type Meta } from "../lib/api";
import { label } from "../lib/format";
import DataTable from "../components/DataTable";
import { ErrorBox, Loading } from "../components/Status";

const UNITS = [["", "All positions"], ["GK", "Goalkeeping"], ["DEF", "Defence"], ["MID", "Midfield"], ["ATT", "Attack"]];

export default function Gaps() {
  const meta = useApi<Meta>(url("/meta"));
  const [club, setClub] = useState("Arsenal");
  const [unit, setUnit] = useState("");
  const [age, setAge] = useState(28);
  const [onlyBand, setOnlyBand] = useState(false);
  const res = useApi<G>(url(`/clubs/${encodeURIComponent(club)}/gaps`, { unit: unit || null, max_age: age, only_below_band: onlyBand }));
  const clubs = meta.data ? Array.from(new Set([...meta.data.profiled_clubs, ...meta.data.clubs])).sort() : [club];

  return (
    <>
      <div className="page-title">
        <div><h1>Gap analysis</h1><p>Each unit is measured against its own tactical archetype, on the metrics that describe its job, then matched with players who would plug the gap at a fair price.</p></div>
      </div>
      <section className="card">
        <div className="filters">
          <label className="field">Club<select value={club} onChange={(e) => setClub(e.target.value)}>{clubs.map((c) => <option key={c}>{c}</option>)}</select></label>
          <label className="field">Department<select value={unit} onChange={(e) => setUnit(e.target.value)}>{UNITS.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></label>
          <label className="field">Max age: {age}<input type="range" min={18} max={34} value={age} onChange={(e) => setAge(+e.target.value)} /></label>
          <label className="check"><input type="checkbox" checked={onlyBand} onChange={(e) => setOnlyBand(e.target.checked)} />Only clear bargains</label>
        </div>
      </section>
      {res.loading && <Loading what={`Analysing ${club}`} />}
      {res.error && <ErrorBox error={res.error} />}
      {res.data?.status === "no_profile" && <div className="notice">No profiled unit for {club} here: too few players with 400+ minutes.</div>}
      {res.data?.status === "no_gaps" && <div className="notice">{club} meets or beats its target on every metric checked.</div>}
      {res.data?.gaps.map((g) => (
        <section key={`${g.pos_group}-${g.metric}`} className="card">
          <div className="gap-head">
            <strong>{g.unit} gap: {label(g.metric)}</strong><br />
            {g.archetype
              ? <>{club}'s {g.unit.toLowerCase()} plays <b>{g.archetype}</b>, but its {label(g.metric)} is <b>{g.gap.toFixed(2)} SD</b> below that blueprint</>
              : <>{club}'s {g.unit.toLowerCase()} {label(g.metric)} is <b>{g.gap.toFixed(2)} SD</b> below the average unit</>}
            {" "}({g.club_value.toFixed(2)} vs {g.peer_mean.toFixed(2)} for the average club).
          </div>
          {g.candidates.length
            ? <DataTable rows={g.candidates} cols={["player", "squad", "pos_clean", "age_clean", g.metric, "actual_value_m", "pred_value_low_m", "predicted_value_m", "edge_z", "surplus_pct"]} signed={["surplus_pct", "edge_z"]} caption={`Candidates for ${label(g.metric)}`} />
            : <p className="muted">No recruitable player above average at this metric is priced below their value with these filters.</p>}
        </section>
      ))}
    </>
  );
}
