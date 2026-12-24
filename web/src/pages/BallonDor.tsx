import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { enc, url, useApi, type Row } from "../lib/api";
import { season } from "../lib/format";
import { useUrlState } from "../lib/urlState";
import { HeadlineBars, LabelledScatter, numTick, RaceStack, surname, ValueLines, type ChartProps } from "../components/charts";
import ChartCard from "../components/ChartCard";
import DataTable from "../components/DataTable";
import PageHeader, { Freshness } from "../components/PageHeader";
import Sections from "../components/Sections";
import { PlotCard, STATS, useDates } from "../components/pages/bits";
import { EmptyState, ErrorBox, Skeleton } from "../components/Status";

interface RaceRow {
  rank: number; player_name: string; team_title: string; league: string; games: number; time: number;
  goals: number; assists: number; xG: number; npxG?: number | null; xA: number; g_plus_a: number; g_plus_a_per90: number; ucl_g_plus_a: number | null; ucl_stage: string | null;
  individual: number; team: number | null; fair_play: number | null; race_score: number; why: string | null; held_back: string | null;
  stattrick_player: string | null; previous_rank: number | null;
}
type Aspect = "individual" | "team" | "fair_play";
interface Part { key: string; aspect: Aspect; label: string; note: string; points: number; has_data: boolean; national?: boolean }
interface Tournament { name: string; starts: string; ends: string; counted: boolean }
interface TrackSeason { award: number; winner: string; winner_rank: number | null }
interface Race {
  points_known?: number; season: string | null; team_data: boolean; ucl_data: boolean; contenders: number;
  parts: Part[]; league_weights: Record<string, number>;
  national?: { trophies: Record<string, number>; points: number; this_season: Tournament[] };
  track_record: { seasons: TrackSeason[]; winners_first: number } | null;
  rows: RaceRow[]; history: { player: string; points: { date: string; rank: number; race_score: number }[] }[];
}
const points = (r: RaceRow, key: string) => (r as unknown as Record<string, number | null>)[`points_${key}`] ?? 0;
const day = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const nameOf = (r: RaceRow) => r.stattrick_player ?? r.player_name;
// "12.3 expected goals and assists" in plain words. Understat's number leaves penalties out, while the charts here keep them in. FotMob's always has them.
const plain = (r: RaceRow, s: string | null) => s?.replace(/([\d.]+) expected goals and assists/, (_, n: string) => `chances worth ${n} goals and assists${r.npxG == null || r.npxG === r.xG ? "" : " without penalties"}`).replace(/^./, (c) => c.toUpperCase()) ?? null;

export default function BallonDor() {
  const nav = useNavigate(), dates = useDates();
  const res = useApi<Race>(url("/ballon-dor", { limit: 30 })), d = res.data;
  const [share, setShare] = useState<number | null>(null);
  const { v: { all, league }, set } = useUrlState({ all: false, league: "" });

  const parts = useMemo(() => d?.parts.filter((p) => p.has_data) ?? [], [d]);
  const rows = useMemo(() => (d?.rows ?? []).map((r) => {
    // the slider splits what fair play leaves between player and club; each part keeps its share of its own side
    const fair = r.fair_play == null ? 0 : (d!.parts.find((p) => p.key === "fair_play")?.points ?? 0) / 100;
    const want: Partial<Record<Aspect, number>> = share === null || r.team == null ? {} : { individual: (1 - fair) * (1 - share / 100) * r.individual, team: (1 - fair) * (share / 100) * r.team };
    const sum = (a: Aspect) => d!.parts.filter((p) => p.aspect === a).reduce((t, p) => t + points(r, p.key), 0);
    const made = d!.parts.filter((p) => p.has_data).map((p) => ({ key: p.key, label: p.label, points: points(r, p.key) * (want[p.aspect] !== undefined ? want[p.aspect]! / (sum(p.aspect) || 1) : 1) }));
    return { ...r, made, score: share === null ? r.race_score : made.reduce((t, p) => t + p.points, 0) };
  }).sort((a, b) => b.score - a.score).map((r, i) => ({ ...r, place: i + 1 })), [d, share]);

  if (res.error) return <ErrorBox error={res.error} retry={res.retry} />;
  if (!d) return <><PageHeader title="Ballon d'Or race" tone="night" motif="circle" finding={null} /><Skeleton height={420} what="Loading the race" /></>;
  if (!rows.length) return <EmptyState action={<Link className="btn" to="/screener">Find bargains</Link>}>The race table appears after the next weekly data run.</EmptyState>;

  const [first, second] = rows, lead = first.score - second.score, yr = season(d.season);
  const open = (name: string) => { const r = rows.find((x) => nameOf(x) === name); if (r?.stattrick_player) nav(`/player/${enc(r.stattrick_player)}`); };
  const missing = d.parts.filter((p) => !p.has_data && !p.national).map((p) => p.label.replace(/^(Club|League|All)/, (m) => m.toLowerCase()));
  const known = d.points_known != null && d.points_known < 99.5 ? Math.round(d.points_known) : 0;
  const ahead = d.national?.this_season.filter((t) => !t.counted && t.starts > new Date().toISOString().slice(0, 10)) ?? [], inScore = d.national?.this_season.filter((t) => t.counted) ?? [], summerCup = d.national?.this_season.some((t) => ["World Cup", "Euro"].includes(t.name));
  const tracked = rows.some((r) => r.previous_rank != null), dates2 = new Set(d.history.flatMap((h) => h.points.map((p) => p.date))).size > 1;
  const sumOf = (a: Aspect) => d.parts.filter((p) => p.aspect === a).reduce((t, p) => t + p.points, 0), usual = Math.round((100 * sumOf("team")) / ((sumOf("team") + sumOf("individual")) || 1));

  // a score without team results or the Champions League must not pass for a prediction
  const only = !d.team_data && !d.ucl_data ? "league games only" : !d.ucl_data ? "without the Champions League" : "", asOf = [only.replace(/^./, (c) => c.toUpperCase()), dates.stats?.replace("Stats: ", "")].filter(Boolean).join(", ");
  const by = share === null ? `${surname(nameOf(first))} ahead of ${surname(nameOf(second))} by ${lead < 0.05 ? "a hair" : lead.toFixed(1)}` : "";
  const shown = rows.slice(0, all ? 30 : 10);
  const stack = (p: ChartProps) => <RaceStack rows={(p.width ? rows.slice(0, 10) : shown).map((r) => ({ name: nameOf(r), club: r.team_title, total: r.score, pick: r.stattrick_player ? nameOf(r) : undefined, parts: r.made }))} onPick={open} {...p} />;
  const xgi = (r: RaceRow) => r.xG + r.xA, byDiff = [...rows].sort((a, b) => (b.g_plus_a - xgi(b)) - (a.g_plus_a - xgi(a))), hot = byDiff[0], cold = byDiff[byDiff.length - 1];
  const named = [...new Set([hot, byDiff[1], cold, byDiff[byDiff.length - 2], ...rows.slice(0, 6)].map(nameOf))];
  const luck = (p: ChartProps) => <LabelledScatter points={rows.map((r) => ({ name: nameOf(r), sub: r.team_title, x: +xgi(r).toFixed(1), y: r.g_plus_a, tone: Math.abs(r.g_plus_a - xgi(r)) < 1 ? "fair" as const : r.g_plus_a > xgi(r) ? "under" as const : "over" as const }))}
    labels={named} diagonal="As expected" sides={["Running hot", "Running cold"]} toneLabels={{ under: "More than expected", fair: "Within 1", over: "Fewer than expected" }} xLabel="Goals + assists their chances were worth" yLabel="Goals + assists they have" onPick={open} {...p} />;
  const rate = [...rows].sort((a, b) => b.g_plus_a_per90 - a.g_plus_a_per90).slice(0, 12);
  const perGame = (p: ChartProps) => <HeadlineBars rows={rate.map((r) => ({ name: nameOf(r), sub: `${r.team_title} · ${r.time} min`, value: r.g_plus_a_per90, pick: nameOf(r) }))} valueLabel="Goals + assists per full match" format={(v) => v.toFixed(2)} highlight={rate.slice(0, 3).map(nameOf)} onPick={open} {...p} />;
  const leagues = [...new Set(rows.map((r) => r.league))];
  const table = rows.filter((r) => !league || r.league === league).map((r) => ({ player: nameOf(r), squad: r.team_title, linked: !!r.stattrick_player, place: r.place, move: r.previous_rank == null ? null : r.previous_rank - r.rank, games: r.games, ga: r.g_plus_a, exp: +xgi(r).toFixed(1), ucl: r.ucl_g_plus_a, time: r.time, club: r.team == null ? null : Math.round(r.team), score: +r.score.toFixed(1), why: plain(r, r.why), held: plain(r, r.held_back) })) as Row[];

  return (
    <>
      <PageHeader title="Ballon d'Or race" tone="night" motif="circle" eyebrow={`Who is having the best season? ${yr}, our score so far${only ? `, ${only}` : ""}`} actions={<Freshness />}
        finding={`${nameOf(first)} leads ${surname(nameOf(second))} by ${lead < 0.05 ? "a hair" : `${lead.toFixed(1)} points`}, with ${first.g_plus_a} goals and assists in ${first.games} games.`}>
        <ol className="podium">
          {rows.slice(0, 3).map((r) => (
            <li key={r.player_name}>
              <span className="place">{r.place}</span>
              <h2>{r.stattrick_player ? <Link to={`/player/${enc(r.stattrick_player)}`}>{nameOf(r)}</Link> : nameOf(r)}</h2>
              <div className="muted">{r.team_title} · {r.league}</div>
              <dl><div><dt>Race Score</dt><dd className="main">{r.score.toFixed(1)}</dd></div><div><dt>Goals</dt><dd>{r.goals}</dd></div><div><dt>Assists</dt><dd>{r.assists}</dd></div><div><dt>Games</dt><dd>{r.games}</dd></div></dl>
            </li>
          ))}
        </ol>
        {missing.length > 0 && <div className="small muted">Not counted yet: {missing.join("; ")}. {missing.length > 1 ? "They join" : "It joins"} the score with a later update.{known ? ` Until then the score rests on ${known} of its 100 points.` : ""}</div>}
      </PageHeader>

      <Sections label="Ballon d'Or race" of={[
        { key: "race", name: "The race", ids: ["race", "weeks"], body: <>
      <PlotCard id="race" title="What each score is made of" read="Each colour is one part of the score, and the longest bar leads the race. The full recipe is under How the score works." words={["race"]} question={`${surname(nameOf(first))} ${advantage(first, second, parts)}`}
        hook={by ? `Ballon d'Or race: our score has ${by}` : `Ballon d'Or race: ${nameOf(first)} leads with these weights`} from={STATS} asOf={asOf} path="/ballon-dor" draw={stack}
        actions={<button type="button" className="btn-sm" aria-pressed={all} onClick={() => set({ all: !all })}>{all ? "Top 10" : "All 30"}</button>}
        table={<DataTable rows={shown.map((r) => ({ player: nameOf(r), squad: r.team_title, ...Object.fromEntries(r.made.map((p) => [p.key, +p.points.toFixed(1)])), score: +r.score.toFixed(1) }))} cols={["player", "squad", ...parts.map((p) => p.key), "score"]} headers={{ ...Object.fromEntries(parts.map((p) => [p.key, p.label])), score: "Race Score" }} phoneCols={["player", parts[0]?.key, "score"]} rank />} />

      {d.team_data && (
        <section className="card">
          <div className="chart-head"><div><h2>What if winning counted for more?</h2><p>We start at {usual}% for team success. With anything from 38% to 50%, our score puts four of the last five real winners first. Drag the slider to try your own split, and the chart and the top 30 change with it.</p></div>
            <div className="chart-actions"><button type="button" className="btn-sm" onClick={() => setShare(0)}>Player only</button><button type="button" className="btn-sm" disabled={share === null} onClick={() => setShare(null)}>Reset</button></div></div>
          <label className="field">{inScore.length ? "Club and country success" : "Club success"} {share ?? usual}%, player {100 - (share ?? usual)}%<input type="range" min={0} max={100} value={share ?? usual} onChange={(e) => setShare(+e.target.value)} /></label>
        </section>
      )}
      {dates2 ? (
        <PlotCard id="weeks" title="Week by week" question="The Race Score of the four leaders after each weekly update." hook={`How ${nameOf(first)} took the lead in our Ballon d'Or score`} from={STATS} asOf={dates.stats} path="/ballon-dor"
          draw={(p) => <ValueLines series={d.history.slice(0, 4).map((h) => ({ name: h.player, points: h.points.map((x) => ({ x: x.date, y: x.race_score })) }))} yLabel="Race Score" yFormat={numTick} tipFormat={(v) => v.toFixed(1)} zero={false} {...p} />} />
      ) : null}
        </> },
        { key: "all", name: "The top 30", body: <section className="card">
        <div className="chart-head"><h2>The top 30</h2>
          <div className="chips" role="group" aria-label="League">{["", ...leagues].map((l) => <button key={l} type="button" className={`chip toggle ${league === l ? "on" : ""}`} aria-pressed={league === l} onClick={() => set({ league: l })}>{l || "All leagues"}</button>)}</div></div>
        <DataTable rows={table} caption="Ballon d'Or race" words={["race", "chances"]} initialSort={{ col: "score", dir: "desc" }}
          cols={["player", "squad", "score", ...(tracked && share === null ? ["move"] : []), "ga", "exp", ...(d.ucl_data ? ["ucl"] : []), "time", ...(d.team_data ? ["club"] : []), "why"]} phoneCols={["player", "ga", "score"]}
          headers={{ score: "Race Score", move: "Move", ga: "Goals + assists", exp: "Chances worth", ucl: "In the Champions League", time: "Minutes", club: "Club score", why: "The case for and against" }}
          render={{ player: (r) => <><span className="place-no">{r.place}</span>{r.linked ? <Link to={`/player/${enc(String(r.player))}`}>{r.player}</Link> : r.player}</>,
            move: (r) => { const m = r.move as number | null; return m === null ? <span className="muted">new</span> : m === 0 ? <span className="muted">–</span> : <span className={m > 0 ? "pos" : "neg"} aria-label={`${m > 0 ? "up" : "down"} ${Math.abs(m)}`}>{m > 0 ? "▲" : "▼"} {Math.abs(m)}</span>; },
            score: (r) => <span className="bar-cell"><span className="mini-bar" aria-hidden="true"><span style={{ left: 0, width: `${r.score}%`, background: "var(--s1)" }} /></span><strong>{(r.score as number).toFixed(1)}</strong></span>,
            why: (r) => <span className="case">{r.why ? `${r.why}.` : ""}{r.held && <> <b>But:</b> {String(r.held).replace(/^(Only|No|Less|Few|Chances)\b/, (x) => x.toLowerCase())}.</>}</span> }} />
      </section> },
        { key: "form", name: "Luck and form", ids: ["luck", "rate"], body: <div className="split-7-5">
        <PlotCard id="luck" title="Who is running hot, and who is out of luck?" read="Every dot is one player. On the line, they have exactly the goals and assists their chances deserved. Above it they have more, below it fewer." words={["chances", "xg_per90", "xag_per90"]} question={`Among the top 30 in the race: ${nameOf(hot)} has ${hot.g_plus_a} goals and assists from chances worth ${xgi(hot).toFixed(1)}. ${nameOf(cold)} has ${cold.g_plus_a} from ${xgi(cold).toFixed(1)}.`}
          hook={`${nameOf(hot)} has ${hot.g_plus_a} goals and assists from chances worth ${xgi(hot).toFixed(1)}`} from={STATS} asOf={dates.stats} path="/ballon-dor" draw={luck}
          table={{ rows: table, cols: ["player", "squad", "ga", "exp"], headers: { ga: "Goals + assists", exp: "Chances worth" } }} />
        <PlotCard id="rate" title="Most goals and assists per match" question="Goals and assists for every full match (90 minutes) played, among the top 30 in the race." hook={`${nameOf(rate[0])} has a goal or assist every ${Math.round(90 / rate[0].g_plus_a_per90)} minutes in the league`} from={STATS} asOf={dates.stats} path="/ballon-dor" draw={perGame} />
      </div> },
        { key: "score", name: "How the score works", body: <>
      <div className="grid wide">
        <ChartCard title="Where the 100 points come from" question="The best player on each part gets all its points, and the rest get a share. Voters judge the player first, then what the team won, then fair play."
          source={missing.length ? "Parts with no data yet are left out, and the others count for more until then." : undefined}>
          <HeadlineBars rows={[...parts].sort((a, b) => b.points - a.points).map((p) => ({ name: p.label, sub: p.note, value: p.points }))} valueLabel="Points" format={(v) => v.toFixed(0)} />
        </ChartCard>
        <ChartCard title="A goal counts for more in a stronger league" question="What a league goal is worth, with the strongest league at 1." source="Based on UEFA's ranking of leagues over five years and Opta's club ratings. Champions League goals aren't adjusted: everyone there faces the same field.">
          <HeadlineBars rows={Object.entries(d.league_weights).sort((a, b) => b[1] - a[1]).map(([name, value]) => ({ name, value }))} valueLabel="League weight" format={(v) => v.toFixed(2)} />
        </ChartCard>
      </div>
      {d.national && (
        <ChartCard title="What each national team trophy is worth" question={`A World Cup can move ${d.national.points} of the 100 points. The others count for less, with the World Cup at 1.`}
          source="Our own call, based on how much FIFA's ranking lets each tournament count and on how strong its teams are. Only a player's best tournament of the season counts.">
          <HeadlineBars rows={Object.entries(d.national.trophies).sort((a, b) => b[1] - a[1]).map(([name, value]) => { const t = d.national!.this_season.find((x) => x.name === name); return { name, sub: t ? (t.counted ? "In this season's score" : ahead.includes(t) ? `Joins from ${day(t.starts)}` : "Results not in yet") : "Not played this season", value }; })} valueLabel="Trophy weight" format={(v) => v.toFixed(2)} />
        </ChartCard>
      )}
      {ahead.length > 0 && <p className="small muted">{summerCup ? "" : "There is no World Cup or Euro this season. The 2026 World Cup counted towards the 2026 award. "}Goals, assists and results at the next national tournament, the {ahead[0].name}, join the score once it starts on {day(ahead[0].starts)}.</p>}
      {d.track_record && (
        <section className="card">
          <div className="chart-head"><div><h2>Would it have picked the real winners?</h2><p>We ran the same score on the last {d.track_record.seasons.length} awards. It puts the real winner first in {d.track_record.winners_first}.</p></div></div>
          <ol className="track">{d.track_record.seasons.map((s) => <li key={s.award} className={s.winner_rank === 1 ? "hit" : ""}><span className="small">{s.award}</span><strong>{s.winner}</strong><span className="rk">{s.winner_rank ? `#${s.winner_rank}` : "–"}</span><span className="small">{s.winner_rank === 1 ? "Picked first" : "in our ranking"}</span></li>)}</ol>
          <div className="small muted">National team tournaments count here too. We chose the points with these same awards in mind, so this doesn't prove the score can predict the next one. It gives deep midfielders less credit than voters do. Only players in the top five leagues with at least 30% of the busiest player's minutes are ranked: {d.contenders.toLocaleString("en-GB")} this season.{!dates2 && " A week-by-week chart appears after a second weekly update."}</div>
        </section>
      )}
        </> },
      ]} />
    </>
  );
}

/** "wins it on all-round play (+5.4), and gives back 5.7 on goals": what separates first from second. */
function advantage(a: { made: { label: string; points: number }[] }, b: RaceRow & { made: { label: string; points: number }[] }, parts: Part[]) {
  const gap = parts.map((p, i) => ({ l: p.label.replace(/^(League|All|Minutes|Fair|Club)/, (m) => m.toLowerCase()), v: a.made[i].points - b.made[i].points })).sort((x, y) => y.v - x.v), best = gap[0], worst = gap[gap.length - 1];
  return `gains most on ${surname(nameOf(b))} through ${best.l} (+${best.v.toFixed(1)} points)${worst.v < -0.5 ? ` and loses most on ${worst.l} (−${Math.abs(worst.v).toFixed(1)})` : ""}.`;
}
