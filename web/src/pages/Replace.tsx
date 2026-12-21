import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { url, useApi, type Meta, type Replace as R } from "../lib/api";
import { eur } from "../lib/format";
import { useShortlist } from "../lib/shortlist";
import PlayerSearch from "../components/PlayerSearch";
import DataTable, { downloadCsv } from "../components/DataTable";
import { ErrorBox, Loading } from "../components/Status";

const COLS = ["player", "squad", "pos_clean", "age_clean", "similarity", "fit", "actual_value_m", "predicted_value_m", "edge_z", "forecast_change_pct", "contract_years_left"];

export default function Replace() {
  const [sp, setSp] = useSearchParams();
  const player = sp.get("player") ?? "";
  const meta = useApi<Meta>(url("/meta"));
  const sl = useShortlist();
  const [club, setClub] = useState("");
  const [budget, setBudget] = useState<number | null>(null);
  const [age, setAge] = useState(28);
  const [samePos, setSamePos] = useState(true);
  const [rank, setRank] = useState("blend");
  const res = useApi<R>(player ? url("/replace", { player, club: club || null, max_value: budget, max_age: age, same_position: samePos, rank_by: rank }) : null);

  return (
    <>
      <div className="page-title">
        <div><h1>Replace a player</h1><p>The same profile, cheaper, and suited to the buying club. Keeps only players you could plausibly sign: active this season, within budget and age, not already at the club.</p></div>
      </div>
      <section className="card">
        <div className="filters">
          <div className="field">Player to replace<PlayerSearch placeholder={player || "Search a player"} label="Player to replace" onPick={(p) => { setSp({ player: p }); setClub(""); setBudget(null); }} /></div>
          <label className="field">Buying club
            <select value={club || res.data?.club || ""} onChange={(e) => setClub(e.target.value)}>
              {(meta.data?.profiled_clubs ?? []).map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="field">Budget: {eur(budget ?? res.data?.max_value)}<input type="range" min={1} max={200} value={budget ?? res.data?.max_value ?? 20} onChange={(e) => setBudget(+e.target.value)} /></label>
          <label className="field">Max age: {age}<input type="range" min={17} max={36} value={age} onChange={(e) => setAge(+e.target.value)} /></label>
          <label className="field">Rank by
            <select value={rank} onChange={(e) => setRank(e.target.value)}>
              <option value="blend">Blend</option><option value="similarity">Similarity</option><option value="edge">Value edge</option><option value="fit">Club fit</option>
            </select>
          </label>
          <label className="check"><input type="checkbox" checked={samePos} onChange={(e) => setSamePos(e.target.checked)} />Same position only</label>
        </div>
      </section>
      {!player && <div className="state">Pick the player you need to replace.</div>}
      {res.loading && <Loading what="Finding replacements" />}
      {res.error && <ErrorBox error={res.error} />}
      {res.data && (res.data.rows.length === 0 ? (
        <div className="notice">No one fits. Raise the budget or age limit, or untick "Same position only".</div>
      ) : (
        <section className="card">
          <h2>Replacing {player} at {res.data.club}</h2>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button type="button" className="btn ghost" onClick={() => downloadCsv(res.data!.rows, COLS, "stattrick_replace.csv")}>Download CSV</button>
            <button type="button" className="btn ghost" onClick={() => sl.add(res.data!.rows.slice(0, 5).map((r) => String(r.player)))}>+ Add top 5 to shortlist</button>
          </div>
          <DataTable rows={res.data.rows} cols={COLS} headers={{ fit: `Fit to ${res.data.club}` }} signed={["edge_z", "forecast_change_pct"]} caption="Replacement candidates" />
          <div className="small muted">Similarity describes style, not quality. Value edge is how far the price sits below the performance value in fair-band units. Blank fit means too few players at the club to profile. Blend is half similarity, a quarter edge, a quarter fit.</div>
        </section>
      ))}
    </>
  );
}
