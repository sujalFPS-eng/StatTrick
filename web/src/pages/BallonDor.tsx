import { Fragment, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { enc, url, useApi } from "../lib/api";
import { RaceTrend } from "../components/charts";
import { ErrorBox, Loading } from "../components/Status";

interface RaceRow {
  rank: number; player_name: string; team_title: string; league: string; position: string; games: number; time: number;
  goals: number; assists: number; npxG: number; xA: number; g_plus_a: number; g_plus_a_per90: number;
  league_weight: number; rating: number | null; ucl_goals: number | null; ucl_assists: number | null; ucl_g_plus_a: number | null; ucl_stage: string | null;
  individual: number; team: number | null; fair_play: number | null; race_score: number; why: string | null; held_back: string | null;
  stattrick_player: string | null; previous_rank: number | null;
}
interface Part { key: string; aspect: "individual" | "team" | "fair_play"; label: string; note: string; points: number; has_data: boolean }
interface TrackSeason { award: number; winner: string; winner_rank: number | null; top10_hits: number; top10_in_data: number }
interface Race {
  season: string | null; team_data: boolean; ucl_data: boolean; contenders: number;
  parts: Part[]; league_weights: Record<string, number>;
  track_record: { seasons: TrackSeason[]; winners_first: number } | null;
  rows: RaceRow[]; history: { player: string; points: { date: string; rank: number; race_score: number }[] }[];
}

const partValue = (r: RaceRow, key: string) => (r as unknown as Record<string, number | null>)[`part_${key}`];
const partPoints = (r: RaceRow, key: string) => (r as unknown as Record<string, number | null>)[`points_${key}`];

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
    // the slider splits what is left after fair play; without it, show the published score
    const fair = res.data.parts.find((p) => p.key === "fair_play")?.points ?? 0;
    return res.data.rows
      .map((r) => {
        if (teamShare === null || r.team == null) return { ...r, score: r.race_score };
        const wt = teamShare / 100;
        const f = r.fair_play == null ? 0 : fair / 100;
        return { ...r, score: (1 - f) * ((1 - wt) * r.individual + wt * r.team) + f * (r.fair_play ?? 0) };
      })
      .sort((a, b) => b.score - a.score)
      .map((r, i) => ({ ...r, whatIfRank: i + 1 }));
  }, [res.data, teamShare]);

  if (res.loading) return <Loading what="Loading the race" />;
  if (res.error || !res.data) return <ErrorBox error={res.error ?? "no data"} />;
  const d = res.data;
  if (!d.rows.length) return <div className="state">The race table isn't built yet. It appears after the next weekly data run.</div>;
  const tracked = d.rows.some((r) => r.previous_rank != null);
  const sum = (aspect: Part["aspect"]) => d.parts.filter((p) => p.aspect === aspect).reduce((t, p) => t + p.points, 0);
  const defaultShare = Math.round((100 * sum("team")) / (sum("team") + sum("individual")));
  const share = teamShare ?? defaultShare;
  const custom = teamShare !== null && teamShare !== defaultShare;
  const hasData = (key: string) => d.parts.some((p) => p.key === key && p.has_data);
  const leagues = Object.entries(d.league_weights).sort((a, b) => b[1] - a[1]);
  const [first, second, third] = rows;

  return (
    <>
      <div className="page-title">
        <div>
          <h1>Ballon d'Or race</h1>
          <p>Who would win if voting closed today, {d.season}. The Race Score follows the award's own criteria: individual performance first, then team success, then fair play. Goals in stronger leagues count for more. {d.contenders.toLocaleString("en-GB")} regular starters are ranked.</p>
        </div>
      </div>
      {!hasData("league_form") && <div className="notice">Club results aren't in the score yet. They're added after the next weekly data run.</div>}
      {!hasData("ucl_output") && <div className="notice">Champions League goals and assists aren't in the score yet. They're added after the next weekly data run.</div>}

      <div className="row">
        {[first, second, third].filter(Boolean).map((r, i) => (
          <section key={r.player_name} className={`card ${i === 0 ? "hero" : ""}`} style={{ flex: i === 0 ? "2 1 420px" : "1 1 240px", minHeight: 0 }}>
            <div className="chips"><span className="chip">#{i + 1}</span><span className="chip">{r.team_title}</span></div>
            <h2 style={{ fontSize: i === 0 ? 44 : 28, lineHeight: 1 }}>{r.stattrick_player ? <Link to={`/player/${enc(r.stattrick_player)}`} style={{ color: "inherit" }}>{r.player_name}</Link> : r.player_name}</h2>
            <div style={{ display: "flex", gap: 24, flexWrap: "wrap", marginTop: "auto" }}>
              <div><div style={{ opacity: 0.8, fontSize: 13 }}>Race Score</div><div className="stat-num">{r.score.toFixed(1)}</div></div>
              <div><div style={{ opacity: 0.8, fontSize: 13 }}>Goals + assists</div><div className="stat-num">{r.g_plus_a}</div></div>
              <div><div style={{ opacity: 0.8, fontSize: 13 }}>Minutes</div><div className="stat-num">{r.time.toLocaleString("en-GB")}</div></div>
            </div>
            {r.why && <p style={{ margin: 0, fontSize: 14, opacity: 0.9 }}>{r.why}.</p>}
          </section>
        ))}
      </div>

      <section className="card">
        <h2>What if voters weighed it differently?</h2>
        <div className="filters">
          <label className="field">Club success: {share}% · individual {100 - share}%
            <input type="range" min={0} max={100} step={1} value={share} disabled={!d.team_data} onChange={(e) => setTeamShare(+e.target.value)} />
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
              <th className="num" scope="col">League G+A</th><th className="num" scope="col">UCL G+A</th><th className="num" scope="col">Minutes</th>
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
                    <td className="num">{r.ucl_g_plus_a ?? "—"}</td>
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
                      <Breakdown r={r} parts={d.parts} />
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
          Each part is a share of the season's best and is worth this many points out of 100: {d.parts.filter((p) => p.has_data).map((p) => `${p.label} (${Math.round(p.points)})`).join(", ")}.
          A part with no data yet is left out and the rest are scaled up.
        </p>
        <p className="muted" style={{ lineHeight: 1.6, margin: 0 }}>
          League weights: {leagues.map(([name, w]) => `${name} ${w.toFixed(2)}`).join(", ")}. They come from UEFA's five-year coefficients and Opta's club ratings.
          Champions League goals aren't adjusted, because everyone there faces the same field.
        </p>
        {d.track_record && (
          <p className="muted" style={{ lineHeight: 1.6, margin: 0 }}>
            Checked on the last {d.track_record.seasons.length} awards, it puts the real winner first in {d.track_record.winners_first}: {d.track_record.seasons.map((x) => `${x.award} ${x.winner} (#${x.winner_rank ?? "–"})`).join(", ")}.
            The weights were tuned on those same awards, so read this as a fit, not a forecast. It can't see World Cups or Euros, which swing the vote, and it gives deep midfielders less credit than voters do.
          </p>
        )}
        <p className="muted" style={{ lineHeight: 1.6, margin: 0 }}>
          Only players in the top five leagues with at least 30% of the busiest player's minutes are ranked. Updated weekly.
        </p>
      </section>
    </>
  );
}

function Breakdown({ r, parts }: { r: RaceRow; parts: Part[] }) {
  return (
    <>
      {r.why && <p style={{ margin: "4px 0" }}><strong>Why:</strong> {r.why}.{r.held_back && <> <strong>Held back by:</strong> {r.held_back}.</>}</p>}
      <div style={{ display: "grid", gap: 8, gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", padding: "6px 0" }}>
        {parts.map((p) => {
          const v = partValue(r, p.key);
          const pts = partPoints(r, p.key);
          return (
            <div key={p.key}>
              <div className="small" style={{ display: "flex", justifyContent: "space-between" }}><strong>{p.label}</strong><span>{v == null ? "—" : `${(pts ?? 0).toFixed(1)} of ${p.points.toFixed(0)}`}</span></div>
              <div style={{ height: 8, borderRadius: 4, background: "#fff", marginTop: 4 }}><div style={{ height: 8, borderRadius: 4, width: `${v ?? 0}%`, background: "var(--blue)" }} /></div>
              <div className="small muted">{p.note}</div>
            </div>
          );
        })}
      </div>
    </>
  );
}
