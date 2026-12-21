import { Fragment, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { enc, url, useApi } from "../lib/api";
import { RaceTrend } from "../components/charts";
import { ErrorBox, Loading } from "../components/Status";

interface RaceRow {
  rank: number; player_name: string; team_title: string; league: string; position: string; games: number; time: number;
  goals: number; assists: number; npxG: number; xA: number; g_plus_a: number; g_plus_a_per90: number;
  part_output: number; part_underlying: number; part_per90: number; part_availability: number;
  individual: number; team: number | null; race_score: number; stattrick_player: string | null; previous_rank: number | null;
}
interface Race {
  season: string | null; team_data: boolean; contenders: number;
  weights: { individual: number; team: number }; individual_parts: Record<string, number>;
  rows: RaceRow[]; history: { player: string; points: { date: string; rank: number; race_score: number }[] }[];
}

const PART_NAMES: Record<string, string> = {
  output: "Goals + assists", underlying: "npxG + xA", per90: "G+A per 90", availability: "Minutes",
};

function Move({ r, tracked }: { r: RaceRow; tracked: boolean }) {
  if (!tracked) return <span className="small muted">–</span>;
  if (r.previous_rank == null) return <span className="small muted">new</span>;
  const d = r.previous_rank - r.rank;
  if (d === 0) return <span className="small muted">–</span>;
  return <span className={d > 0 ? "pos" : "neg"} aria-label={`${d > 0 ? "up" : "down"} ${Math.abs(d)}`}>{d > 0 ? "▲" : "▼"} {Math.abs(d)}</span>;
}

function Name({ r }: { r: RaceRow }) {
  return r.stattrick_player ? <Link to={`/player/${enc(r.stattrick_player)}`}>{r.player_name}</Link> : <>{r.player_name}</>;
}

export default function BallonDor() {
  const res = useApi<Race>(url("/ballon-dor", { limit: 30 }));
  const [teamShare, setTeamShare] = useState<number | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const rows = useMemo(() => {
    if (!res.data) return [];
    const wt = (teamShare ?? res.data.weights.team * 100) / 100;
    return res.data.rows
      .map((r) => ({ ...r, score: r.team == null ? r.individual : (1 - wt) * r.individual + wt * r.team }))
      .sort((a, b) => b.score - a.score)
      .map((r, i) => ({ ...r, whatIfRank: i + 1 }));
  }, [res.data, teamShare]);

  if (res.loading) return <Loading what="Loading the race" />;
  if (res.error || !res.data) return <ErrorBox error={res.error ?? "no data"} />;
  const d = res.data;
  if (!d.rows.length) return <div className="state">The race table isn't built yet. It appears after the next weekly data run.</div>;
  const tracked = d.rows.some((r) => r.previous_rank != null);
  const custom = teamShare !== null && teamShare !== d.weights.team * 100;
  const [first, second, third] = rows;

  return (
    <>
      <div className="page-title">
        <div>
          <h1>Ballon d'Or race</h1>
          <p>Who would win if voting closed today, {d.season}. Voters judge one season on individual performance and team success, so the Race Score blends both. {d.contenders.toLocaleString("en-GB")} regular starters are ranked.</p>
        </div>
      </div>
      {!d.team_data && <div className="notice">Club results aren't in the score yet, so this ranks individual output only. They're added after the next weekly data run.</div>}

      <div className="row">
        {[first, second, third].filter(Boolean).map((r, i) => (
          <section key={r.player_name} className={`card ${i === 0 ? "hero" : ""}`} style={{ flex: i === 0 ? "2 1 420px" : "1 1 240px", minHeight: 0 }}>
            <div className="chips"><span className={`chip ${i === 0 ? "" : ""}`}>#{i + 1}</span><span className="chip">{r.team_title}</span></div>
            <h2 style={{ fontSize: i === 0 ? 44 : 28, lineHeight: 1 }}>{r.stattrick_player ? <Link to={`/player/${enc(r.stattrick_player)}`} style={{ color: "inherit" }}>{r.player_name}</Link> : r.player_name}</h2>
            <div style={{ display: "flex", gap: 24, flexWrap: "wrap", marginTop: "auto" }}>
              <div><div style={{ opacity: 0.8, fontSize: 13 }}>Race Score</div><div className="stat-num">{r.score.toFixed(1)}</div></div>
              <div><div style={{ opacity: 0.8, fontSize: 13 }}>Goals + assists</div><div className="stat-num">{r.g_plus_a}</div></div>
              <div><div style={{ opacity: 0.8, fontSize: 13 }}>Minutes</div><div className="stat-num">{r.time.toLocaleString("en-GB")}</div></div>
            </div>
          </section>
        ))}
      </div>

      <section className="card">
        <h2>What if voters weighed it differently?</h2>
        <div className="filters">
          <label className="field">Club success: {Math.round(teamShare ?? d.weights.team * 100)}% · individual {100 - Math.round(teamShare ?? d.weights.team * 100)}%
            <input type="range" min={0} max={100} step={5} value={teamShare ?? d.weights.team * 100} disabled={!d.team_data} onChange={(e) => setTeamShare(+e.target.value)} />
          </label>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button type="button" className="btn ghost" disabled={!d.team_data} onClick={() => setTeamShare(0)}>Individual stats only</button>
            <button type="button" className="btn ghost" disabled={!custom} onClick={() => setTeamShare(null)}>Reset</button>
          </div>
        </div>
      </section>

      <section className="card">
        <h2>Top 30</h2>
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Ballon d'Or race leaderboard</caption>
            <thead><tr>
              <th className="num" scope="col">#</th><th scope="col">Move</th><th scope="col">Player</th><th scope="col">Club</th>
              <th className="num" scope="col">G+A</th><th className="num" scope="col">npxG+xA</th><th className="num" scope="col">Minutes</th>
              <th className="num" scope="col">Individual</th><th className="num" scope="col">Club</th><th scope="col">Race Score</th>
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <Fragment key={r.player_name}>
                  <tr>
                    <td className="num">{r.whatIfRank}</td>
                    <td>{custom ? <span className="small muted">{r.rank === r.whatIfRank ? "–" : `was ${r.rank}`}</span> : <Move r={r} tracked={tracked} />}</td>
                    <td><Name r={r} /></td>
                    <td>{r.team_title}</td>
                    <td className="num">{r.g_plus_a}</td>
                    <td className="num">{(r.npxG + r.xA).toFixed(1)}</td>
                    <td className="num">{r.time.toLocaleString("en-GB")}</td>
                    <td className="num">{r.individual.toFixed(0)}</td>
                    <td className="num">{r.team == null ? "—" : r.team.toFixed(0)}</td>
                    <td>
                      <button type="button" aria-expanded={open === r.player_name} onClick={() => setOpen(open === r.player_name ? null : r.player_name)}
                              style={{ display: "flex", alignItems: "center", gap: 10, background: "none", border: "none", cursor: "pointer", padding: 0, minHeight: 32 }}>
                        <span aria-hidden="true" style={{ width: 120, height: 10, borderRadius: 5, background: "var(--bg)", position: "relative" }}>
                          <span style={{ position: "absolute", inset: 0, width: `${r.score}%`, borderRadius: 5, background: "var(--blue)" }} />
                        </span>
                        <strong>{r.score.toFixed(1)}</strong><span className="small muted">{open === r.player_name ? "▴" : "▾"}</span>
                      </button>
                    </td>
                  </tr>
                  {open === r.player_name && (
                    <tr><td colSpan={10} style={{ whiteSpace: "normal", background: "var(--bg)" }}>
                      <Breakdown r={r} parts={d.individual_parts} />
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
        <div className="small muted">Click a score to see how it's built. Each measure is a share of the season's best, 0 to 100.</div>
      </section>

      <section className="card">
        <h2>Week by week</h2>
        <RaceTrend series={d.history.map((h) => ({ name: h.player, points: h.points.map((p) => ({ date: p.date, score: p.race_score })) }))} />
      </section>

      <section className="card">
        <h2>How the Race Score works</h2>
        <p className="muted" style={{ lineHeight: 1.6, margin: 0 }}>
          Individual ({Math.round(d.weights.individual * 100)}%): goals + assists ({Math.round(d.individual_parts.output * 100)}%), npxG + xA ({Math.round(d.individual_parts.underlying * 100)}%),
          goals + assists per 90 ({Math.round(d.individual_parts.per90 * 100)}%) and minutes ({Math.round(d.individual_parts.availability * 100)}%), each as a share of the season's best.
          Club ({Math.round(d.weights.team * 100)}%): the club's league points per game, from the worst Big-5 club (0) to the best (100).
          Only players with at least 35% of the busiest player's minutes are ranked. Champions League runs and big-match output aren't in the data yet, so they aren't counted.
          Data: Understat, top five leagues, updated weekly.
        </p>
      </section>
    </>
  );
}

function Breakdown({ r, parts }: { r: RaceRow; parts: Record<string, number> }) {
  const bars: [string, number | null, string][] = [
    ...Object.keys(PART_NAMES).map((k) => [PART_NAMES[k], (r as unknown as Record<string, number>)[`part_${k}`], `${Math.round((parts[k] ?? 0) * 100)}% of individual`] as [string, number, string]),
    ["Club points per game", r.team, "club part"],
  ];
  return (
    <div style={{ display: "grid", gap: 8, gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", padding: "6px 0" }}>
      {bars.map(([name, v, note]) => (
        <div key={name}>
          <div className="small" style={{ display: "flex", justifyContent: "space-between" }}><strong>{name}</strong><span>{v == null ? "—" : v.toFixed(0)}</span></div>
          <div style={{ height: 8, borderRadius: 4, background: "#fff", marginTop: 4 }}><div style={{ height: 8, borderRadius: 4, width: `${v ?? 0}%`, background: "var(--blue)" }} /></div>
          <div className="small muted">{note}</div>
        </div>
      ))}
    </div>
  );
}
