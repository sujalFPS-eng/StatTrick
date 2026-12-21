import { useSearchParams } from "react-router-dom";
import { url, useApi, type Compare as C } from "../lib/api";
import { cell, label, short } from "../lib/format";
import PlayerSearch from "../components/PlayerSearch";
import { Radar, SERIES } from "../components/charts";
import { ErrorBox, Loading } from "../components/Status";

const FIELDS = ["squad", "league", "pos_clean", "age_clean", "min", "contract_years_left", "actual_value_m", "predicted_value_m",
  "surplus_value_m", "gls_per90", "ast_per90", "xg_per90", "xag_per90", "prgc_per90", "prgp_per90", "tkl_per90", "int_per90"];

export default function Compare() {
  const [sp, setSp] = useSearchParams();
  const players = sp.getAll("player");
  const res = useApi<C>(players.length ? url("/compare", { player: players }) : null);
  const setPlayers = (ps: string[]) => { const n = new URLSearchParams(); ps.forEach((p) => n.append("player", p)); setSp(n); };

  return (
    <>
      <div className="page-title">
        <div><h1>Head-to-head</h1><p>Up to four players side by side. The radar shows percentiles within the first player's position.</p></div>
      </div>
      <section className="card">
        <div className="chips">
          {players.map((p, i) => (
            <button key={p} type="button" className="chip" style={{ border: "none", cursor: "pointer", display: "inline-flex", gap: 8, alignItems: "center", padding: "10px 14px" }}
                    aria-label={`Remove ${p}`} onClick={() => setPlayers(players.filter((x) => x !== p))}>
              <span aria-hidden="true" style={{ width: 10, height: 10, borderRadius: 3, background: SERIES[i] }} />{p} ✕
            </button>
          ))}
        </div>
        {players.length < 4 && <PlayerSearch placeholder="Add a player" label="Add a player to compare" onPick={(p) => !players.includes(p) && setPlayers([...players, p])} />}
      </section>
      {!players.length && <div className="state">Add two or more players to compare.</div>}
      {res.loading && <Loading />}
      {res.error && <ErrorBox error={res.error} />}
      {res.data && (
        <div className="grid">
          <section className="card">
            <h2>Profile · {res.data.basis_position} basis</h2>
            <Radar axes={res.data.radar.stats.map(short)} series={players.map((p) => ({ name: p, values: res.data!.radar.percentiles[p] ?? [] }))} />
            {res.data.radar.dropped.length > 0 && <div className="small muted">Left off (not recorded for everyone): {res.data.radar.dropped.map(short).join(", ")}</div>}
          </section>
          <section className="card">
            <h2>Side by side</h2>
            <div className="table-wrap">
              <table>
                <thead><tr><th scope="col">Metric</th>{res.data.players.map((p) => <th key={String(p.player)} className="num" scope="col">{String(p.player)}</th>)}</tr></thead>
                <tbody>
                  {FIELDS.filter((f) => res.data!.players.some((p) => p[f] !== undefined)).map((f) => (
                    <tr key={f}><td>{label(f)}</td>{res.data!.players.map((p) => <td key={String(p.player)} className="num">{cell(f, p[f])}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
