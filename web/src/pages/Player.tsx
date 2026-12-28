import { ordinal } from "../components/charts/shared";
import { PlayerNews } from "./News";
import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { enc, url, useApi, type Clone, type Fit, type Meta, type PlayerDetail, type Row, type StudioData, type ValueHistory } from "../lib/api";
import { FORECASTS_ON, NEW_PRICES, PRICE_NOTE } from "../lib/flags";
import { eur, int, label, monthYear, pct, POS_UNIT, posName, posPlural, season, short, years } from "../lib/format";
import { statName, TERMS } from "../lib/glossary";
import { recentPlayers, rememberPlayer } from "../lib/recent";
import { useShortlist } from "../lib/shortlist";
import { useUrlState } from "../lib/urlState";
import { eurTick, FactorBars, LIGHT, numTick, Pizza, Radar, Sparkline, surname, Swarm, ValueLines, whyFactors } from "../components/charts";
import DataTable from "../components/DataTable";
import PageHeader from "../components/PageHeader";
import PlayerSearch from "../components/PlayerSearch";
import Sections from "../components/Sections";
import Term from "../components/Term";
import { nOf, NOUN, pizzaSlices, PlayerStart, PlotCard, READ, STATS, useDates, weakSpots } from "../components/pages/bits";
import { ErrorBox, Loading, Skeleton } from "../components/Status";

/** /player with no name: find somebody, or carry on with the last ones opened. */
export function FindPlayer() {
  const nav = useNavigate(), open = (p: string) => nav(`/player/${enc(p)}`), recent = recentPlayers();
  return (
    <>
      <PageHeader title="Player profiles" motif="circle" finding="Pick a player to see what they are good at, what they are worth and who plays like them."
        actions={<PlayerSearch placeholder="Type a player's name" label="Find a player" onPick={open} />} />
      {recent.length > 0 && <><h2>You looked at</h2><div className="chips">{recent.map((p) => <Link key={p} className="btn ghost" to={`/player/${enc(p)}`}>{p}</Link>)}</div></>}
      <PlayerStart title="The most expensive right now" limit={9} onPick={open} />
    </>
  );
}

export default function Player() {
  const { name = "" } = useParams();
  const detail = useApi<PlayerDetail>(url(`/players/${enc(name)}`));
  if (detail.loading) return <Loading what={`Loading ${name}`} />;
  if (detail.error || !detail.data) return <ErrorBox error={detail.error ?? "unknown error"} retry={detail.retry} />;
  // an old spelling in the address opens the same player under the right one
  if (detail.data.profile.player !== name) return <Navigate to={{ pathname: `/player/${enc(detail.data.profile.player)}`, search: window.location.search, hash: window.location.hash }} replace />;
  return <PlayerView key={name} d={detail.data} />;
}

function PlayerView({ d }: { d: PlayerDetail }) {
  const p = d.profile, unproven = thin(d), now = d.this_season;
  const sl = useShortlist(), month = useDates().month;
  useEffect(() => rememberPlayer(p.player), [p.player]);
  const [first, ...rest] = p.player.split(" ");
  const surplus = p.surplus_value_m ?? 0;
  const band = p.outside_band === 1 ? ["Cheaper than we'd call fair", ""] : p.outside_band === -1 ? ["Dearer than we'd call fair", "orange"] : ["Inside our fair range", ""];
  const estimated = p.predicted_value_m != null;
  // the first things to know: three strengths and three weak spots; every stat is a tab away
  const ranked = pizzaSlices(d).filter((x) => x.pct !== null).sort((a, b) => b.pct! - a.pct!), ends = p.pos_clean !== "GK" && ranked.length >= 6;
  const can = weakSpots(d), top3 = ranked.slice(0, 3), weak3 = ranked.filter((x) => can.has(x.stat) && !top3.includes(x)).slice(-3);
  const tiles = ends ? [...top3, ...weak3].map((x) => ({ stat: x.stat, percentile: x.pct })) : (p.pos_clean === "GK" ? pizzaSlices(d).map((s) => ({ stat: s.stat, percentile: s.pct })) : d.radar).filter((r) => r.percentile != null).slice(0, 6);

  return (
    <>
      {d.current_season && !p.active_now && (
        <div className="notice">{p.left_club
          ? <><strong>Now at {p.squad}.</strong> The stats are from the top five leagues, last at {p.left_club} in {season(p.last_season)}. We don't have {surname(p.player)}'s games since.</>
          : <>No top-five-league minutes in {season(d.current_season)}. The last we have are from {season(p.last_season)}, at {p.squad}.</>}</div>
      )}
      {p.active_now && p.left_club && <div className="notice"><strong>Now at {p.squad}.</strong> The stats are from {p.left_club}, {surname(p.player)}'s club earlier this season.</div>}
      {d.few_minutes && <div className="notice"><strong>Early numbers.</strong> {surname(p.player)} has played only {int(p.min)} league minutes in our data, about {Math.round((p.min ?? 0) / 90)} full matches. {estimated ? "Our estimate and the stats" : "The stats"} can still change a lot.</div>}
      <div className="row">
        <section className="card hero" style={{ flex: "2 1 560px" }}>
          <svg viewBox="0 0 200 200" aria-hidden="true" style={{ position: "absolute", right: -40, bottom: -60, width: 320, opacity: 0.14 }}>
            <circle cx="100" cy="100" r="90" fill="none" stroke="#fff" strokeWidth="6" /><line x1="100" y1="10" x2="100" y2="190" stroke="#fff" strokeWidth="6" /><circle cx="100" cy="100" r="28" fill="none" stroke="#fff" strokeWidth="6" />
          </svg>
          <div className="chips">
            <span className="chip">{posName(p.pos_clean)}</span>
            {p.league ? <Link className="chip" to={`/team/${enc(p.squad)}`}>{p.squad}</Link> : <span className="chip">{p.squad}</span>}
            {p.league && <span className="chip">{p.league}</span>}
          </div>
          <h1 style={{ fontSize: "clamp(44px, 7vw, 72px)", lineHeight: 0.95, letterSpacing: "-0.03em" }}>{first}<br />{rest.join(" ")}</h1>
          {now && <div className="season-now">
            <p>This season, {season(now.season)}, league games only{now.clubs > 1 && ", both clubs together"}</p>
            <dl>{([["Games", now.games], ...(p.pos_clean === "GK" ? [["Clean sheets", now.clean_sheets], ["Saves", now.saves]] : [["Goals", now.goals], ["Assists", now.assists]])] as [string, number | null][]).filter(([, n]) => n != null).map(([name, n]) => <div key={name}><dt>{n === 1 ? name.replace(/s$/, "") : name}</dt><dd>{n}</dd></div>)}</dl>
          </div>}
          <div style={{ marginTop: "auto", display: "flex", flexWrap: "wrap", gap: 28, fontSize: 14, alignItems: "flex-end" }}>
            <div><div style={{ opacity: 0.8 }}>Age</div><div className="stat-num">{p.age_clean != null ? Math.floor(p.age_clean) : "—"}</div></div>
            <div><div style={{ opacity: 0.8 }}>League minutes, last six seasons</div><div className="stat-num">{int(p.min)}</div></div>
            <div><div style={{ opacity: 0.8 }}>Contract left today</div><div className="stat-num">{years(p.contract_years_left)}{p.contract_years_left != null && <small> recorded {month}</small>}</div></div>
            <div style={{ marginLeft: "auto", display: "flex", gap: 8, flexWrap: "wrap", position: "relative" }}>
              <button type="button" className="btn light" onClick={() => (sl.has(p.player) ? sl.remove([p.player]) : sl.add([p.player]))}>
                {sl.has(p.player) ? "✓ On shortlist" : "+ Shortlist"}
              </button>
              <Link className="btn light" to={`/replace?player=${enc(p.player)}`}>Find a cheaper copy</Link>
            </div>
          </div>
        </section>
        <section className="card" style={{ flex: "1 1 300px" }}>
          <h2 className="eyebrow">Price check</h2>
          {!estimated && <p style={{ margin: 0 }}>{p.actual_value_m == null ? `There is no market price for ${surname(p.player)} yet, so there is nothing to check.` : <>The <Term k="actual_value_m">market price</Term> is <strong>{eur(p.actual_value_m)}</strong>, too low for us to make a fair estimate.</>} The stats are all here.</p>}
          {estimated && <>
          <div className="big-num">{eur(p.predicted_value_m)}</div>
          <div className="muted">is <Term k="predicted_value_m">our estimate</Term>. The <Term k="actual_value_m">market price</Term> is <strong style={{ color: "var(--ink)" }}>{eur(p.actual_value_m)}</strong>.</div>
          <span className={`chip ${band[1]}`} style={{ alignSelf: "flex-start", padding: "8px 14px", fontSize: 14 }}>{band[0]}</span>
          <div className="small muted">
            {surplus >= 0 ? "Our estimate is " : "The market price is "}<strong>{eur(Math.abs(surplus))}</strong>{surplus >= 0 ? " above the market price." : " above our estimate."}
            {p.status_premium_m != null && (p.status_premium_m >= 0 ? <> Club, fame and contract would add {eur(p.status_premium_m)} to it.</> : <> Club, fame and contract would take {eur(-p.status_premium_m)} off it.</>)}
          </div>
          {p.priced_at && <div className="small"><strong>This price is from before the move</strong> to {p.squad}, when they played for {p.priced_at} ({month}).</div>}
          {p.pred_value_low_m != null && p.pred_value_high_m != null && p.actual_value_m != null && (
            <div style={{ marginTop: "auto" }}><BandBar low={p.pred_value_low_m} high={p.pred_value_high_m} market={p.actual_value_m} />
              <div className="small muted" style={{ marginTop: 6 }}>{d.range_share == null ? "About 7 in 10 real prices land in a range like this." : `At prices like this, about ${Math.round(10 * d.range_share)} in 10 players land inside our range.`}</div></div>
          )}
          </>}
          {d.last_transfer && <div className="small muted">Last move: {d.last_transfer.from_club} to {d.last_transfer.to_club}, {monthYear(d.last_transfer.date)}, {d.last_transfer.kind === "fee" && d.last_transfer.fee_m != null ? <><strong>{eur(d.last_transfer.fee_m)}</strong> paid</> : d.last_transfer.kind === "free" ? "for free" : d.last_transfer.kind === "loan" ? "on loan" : "fee not made public"}.</div>}
        </section>
      </div>

      <Sections label={`About ${p.player}`} of={[
        { key: "overview", name: "Overview", body: <>
          <div className={FORECASTS_ON ? "grid trio" : "grid"}>
            <section className="card">
              <h2>What is {surname(p.player)} good at?</h2>
              {!tiles.length && <p className="muted" style={{ margin: 0 }}>{tooFew(d)}</p>}
              {(ends ? [["Best at", tiles.slice(0, 3)], ["Weakest at", tiles.slice(3)]] as const : [["", tiles]] as const).filter(([, some]) => some.length).map(([name, some]) => <div key={name}>
                {name && <h3 className="tiles-name">{name}</h3>}
                <div className="tiles">
                  {some.map((t) => (
                  <Link key={t.stat} className="tile" to={`?tab=stats&stat=${t.stat}`} replace title={TERMS[t.stat]?.[1]}>
                    <div className={`v ${(t.percentile ?? 0) < 60 ? "low" : ""}`}>{t.percentile}</div>
                    <div className="l">{short(t.stat)}</div>
                  </Link>
                ))}
                </div>
              </div>)}
              {tiles.length > 0 && <div className="small muted">How many of 100 {posPlural(p.pos_clean)} {surname(p.player)} beats. 50 is the middle. Pick one to see who does it best.{unproven && ` ${tooFew(d)}`}</div>}
            </section>
            {FORECASTS_ON && <ForecastCard p={p} />}
            <FitCard player={p.player} home={p.league ? p.squad : p.left_club ?? p.squad} />
          </div>
          <section className="make-strip">
            <strong>Make your own chart</strong><span>Start with {surname(p.player)}, swap in anyone, save it as a picture or a clip.</span>
            <Link className="btn orange" to={`/studio?player=${enc(p.player)}&chart=${tiles.length > 2 ? "pizza" : "value"}`}>Open Chart Studio</Link>
          </section>
        </> },
        { key: "stats", name: "Stats", ids: ["strengths", "rank"], body: <><StatsCard d={d} /><FormCard player={p.player} unit={POS_UNIT[p.pos_clean]} /></> },
        { key: "price", name: "Price", ids: ["value", "price"], body: <div className={d.why ? "split-7-5" : "stack"}><ValueCard player={p.player} p={p} />{d.why && <WhyCard d={d} />}</div> },
        { key: "similar", name: "Similar players", body: <Clones player={p.player} /> },
        { key: "news", name: "News", body: <PlayerNews player={p.player} /> },
      ]} />
    </>
  );
}

const thin = (d: PlayerDetail) => d.detail_minutes !== undefined && (d.detail_minutes ?? 0) < (d.detail_min_required ?? 450);
/** Why there is nothing to rank. */
const tooFew = (d: PlayerDetail) => !d.detail_minutes && d.stats.some((s) => s.percentile != null) ? "Forward passes and forward runs are blank because nobody has published them since 2024-25." : `${d.detail_minutes ? `Only ${int(d.detail_minutes)} minutes` : "No minutes"} with detailed stats so far. We rank ${surname(d.profile.player)} on the rest after ${d.detail_min_required ?? 450} minutes.`;

function ForecastCard({ p }: { p: PlayerDetail["profile"] }) {
  const chg = p.forecast_change_pct;
  return (
    <section className="card">
      <h2>{p.forecast_for ? `Outlook for ${monthYear(p.forecast_for)}` : "Price outlook"}</h2>
      {p.forecast_value_m == null ? (
        <p className="muted">No forecast right now. The price may have moved too far since the last one was made.</p>
      ) : (
        <>
          <div className="big-num" style={{ fontSize: 48 }}>{eur(p.forecast_value_m)}</div>
          <div className="muted">{pct(chg)} from today's {eur(p.actual_value_m)}</div>
          <div className="small muted">Likely range {eur(p.forecast_low_m)} – {eur(p.forecast_high_m)}. {p.forecast_base_date && `Made from ${monthYear(p.forecast_base_date)} prices. `}Uses past prices, age, club and output.</div>
        </>
      )}
    </section>
  );
}

function FitCard({ player, home }: { player: string; home: string }) {
  const meta = useApi<Meta>(url("/meta"));
  const clubs = meta.data?.profiled_clubs ?? [];
  const [club, setClub] = useState(home);
  const fit = useApi<Fit>(url(`/players/${enc(player)}/fit`, { club }));
  return (
    <section className="card night">
      <h2><Term k="fit">Club fit</Term></h2>
      <div className="big-num" style={{ fontSize: 72, color: "#FF9A4D" }}>{fit.data ? (fit.data.fit_score == null ? "—" : Math.round(fit.data.fit_score)) : "…"}</div>
      <div className="muted" style={{ lineHeight: 1.5 }}>
        {fit.data ? (fit.data.fit_score == null ? `${fit.data.tier}.` : <>
          <strong style={{ color: "#fff" }}>{fit.data.tier}.</strong> {fit.data.target_squad} suit this player better than {Math.round(fit.data.fit_score)} of 100 clubs, going by the transfers clubs really make.
          <ul style={{ margin: "8px 0", paddingLeft: 18 }}>{fit.data.reasons?.map((r) => <li key={r}>{r}</li>)}</ul>
          {!!fit.data.best_clubs?.length && <>Best fits elsewhere: {fit.data.best_clubs.join(", ")}.</>}</>) : " "}
      </div>
      {fit.data?.play && <div className="muted" style={{ lineHeight: 1.5 }}>
        <strong style={{ color: "#fff" }}><Term k="close">{fit.data.play.close >= 70 ? "The teams play alike." : fit.data.play.close >= 35 ? "The teams play a bit differently." : "The teams play very differently."}</Term></strong>{" "}
        {[[fit.data.play.home, fit.data.play.home_words], [fit.data.play.club, fit.data.play.club_words]].map(([c, w]) => (w.length ? `${c} ${(w as string[]).join(" and ")}.` : `${c} are close to the average team.`)).join(" ")} This isn't part of the score.
      </div>}
      <label className="field" style={{ color: "#C3CADB", marginTop: "auto" }}>
        Try another club
        <select value={club} onChange={(e) => setClub(e.target.value)}>
          {(clubs.includes(home) ? clubs : [home, ...clubs]).map((c) => <option key={c}>{c}</option>)}
        </select>
      </label>
    </section>
  );
}

function ValueCard({ player, p }: { player: string; p: PlayerDetail["profile"] }) {
  const dates = useDates(), vh = useApi<ValueHistory>(url(`/players/${enc(player)}/value-history`));
  // hold the space: "Why this price?" would start in this column and jump, wider than its own for a frame
  if (!vh.data && !vh.error) return <section className="card"><Skeleton height={320} /></section>;
  if (!vh.data || vh.data.points.length < 2) return <section className="card"><h2>Market price over time</h2><p className="muted" style={{ margin: 0 }}>We don't have enough past prices to draw this yet.</p></section>;
  const pts = vh.data.points, last = pts[pts.length - 1].date;
  // prices from before January 2026 came from another method, so peaks and changes are only read inside one of the two
  const recent = pts.filter((x) => x.date >= NEW_PRICES), same = recent.length > 1 ? recent : pts, mixed = recent.length > 0 && recent.length < pts.length, since = monthYear(same[0].date);
  const peak = same.reduce((a, b) => ((b.value_m ?? 0) > (a.value_m ?? 0) ? b : a)), now = pts[pts.length - 1].value_m ?? 0, atPeak = now >= (peak.value_m ?? 0);
  return (
    <PlotCard id="value" title="Market price over time" question={atPeak ? `${eur(now)} now, the highest since ${since}.` : `${eur(now)} now. The highest since ${since} was ${eur(peak.value_m)}, in ${monthYear(peak.date)}.`}
      note={mixed && PRICE_NOTE} from="FotMob and Transfermarkt, averaged" asOf={dates.values} path={`/player/${enc(player)}`}
      hook={atPeak ? (same[0].value_m === now ? `${player} is priced at ${eur(now)}` : `${player} went from ${eur(same[0].value_m)} to ${eur(now)} since ${since}`) : `${player} was priced at ${eur(peak.value_m)} in ${monthYear(peak.date)}. By ${new Date(last).toLocaleDateString("en-GB", { month: "long", year: "numeric" })}: ${eur(now)}`}
      draw={(q) => <ValueLines series={[{ name: player, points: pts.map((x) => ({ x: x.date, y: x.value_m })), forecast: FORECASTS_ON && p.forecast_value_m != null && p.forecast_for ? { x: p.forecast_for, y: p.forecast_value_m, low: p.forecast_low_m, high: p.forecast_high_m } : null }]} yLabel="Market price" yFormat={eurTick} tipFormat={eur} {...q} />} />
  );
}

/** The model price taken apart: which facts push it up or down. */
function WhyCard({ d }: { d: PlayerDetail }) {
  const dates = useDates(), w = whyFactors(d.why!), top = w.factors.find((f) => f.name !== "coverage"), name = d.profile.player, says = (v: number) => `${v > 0 ? "adds" : "takes off"} ${Math.abs(Math.round(Math.expm1(v) * 100))}%`;
  return <PlotCard id="price" title="What makes up our estimate?" question={top && `${top.label} ${says(top.value)}, more than anything else. We start from a typical player and change the price for each fact.`} hook={`Why ${name}'s stats point to ${eur(d.profile.predicted_value_m)}`} from="StatTrick estimate" asOf={dates.career} path={`/player/${enc(name)}`} draw={(p) => <FactorBars {...w} {...p} />} />;
}

/** Fair range: where the market price sits against the model's range. */
function BandBar({ low, high, market }: { low: number; high: number; market: number }) {
  const lo = Math.min(low, market) * 0.85, hi = Math.max(high, market) * 1.1, pos = (v: number) => `${((v - lo) / (hi - lo || 1)) * 100}%`;
  return (
    <div>
      <div className="band" role="img" aria-label={`Fair range ${eur(low)} to ${eur(high)}; market price ${eur(market)}`}><div className="fill" style={{ left: pos(low), width: `calc(${pos(high)} - ${pos(low)})` }} /><div className="dot" style={{ left: pos(market) }} /></div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, color: LIGHT.ink2, marginTop: 6 }}><span>Fair range {eur(low)} – {eur(high)}</span><span><span style={{ color: "var(--orange)" }}>●</span> Market {eur(market)}</span></div>
    </div>
  );
}

function Clones({ player }: { player: string }) {
  const [k, setK] = useState(5);
  const [samePos, setSamePos] = useState(false);
  const c = useApi<Clone[]>(url(`/players/${enc(player)}/clones`, { top_k: k, same_position: samePos }));
  const strong = (c.data ?? []).filter((x) => (x.confidence ?? 0) >= 30), weak = (c.data?.length ?? 0) - strong.length;
  return (
    <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="page-title" style={{ alignItems: "center" }}>
        <h2 style={{ fontSize: 26 }}>Who plays like {surname(player)}?</h2>
        <div style={{ display: "flex", gap: 14, flexWrap: "wrap", alignItems: "center" }}>
          <label className="check"><input type="checkbox" checked={samePos} onChange={(e) => setSamePos(e.target.checked)} />Same position only</label>
          <button type="button" className="btn ghost" onClick={() => setK(k === 5 ? 10 : 5)}>{k === 5 ? "Show 10" : "Show 5"}</button>
        </div>
      </div>
      {c.loading && !c.data && <Loading what="Finding similar players" />}
      {c.error && <ErrorBox error={c.error} retry={c.retry} />}
      {c.data && !strong.length && <section className="card muted">We don't have enough detailed stats to find players like {surname(player)}.</section>}
      {weak > 0 && strong.length > 0 && <div className="small muted">{weak} {weak === 1 ? "player is" : "players are"} left out because we have too few stats to be sure.</div>}
      {strong.length > 0 && <div className="small muted">Players whose stats look most like {surname(player)}'s. It says who plays in a similar way, not who is as good.</div>}
      {strong.length > 0 && (
        <div className="clones">
          {strong.map((x) => (
            <Link key={x.player} to={`/player/${enc(x.player)}`} className="clone"
                  title={x.alike.length ? `Alike in ${x.alike.map((a) => short(a.stat)).join(", ")}` : undefined}>
              <div className="top"><span>{x.squad} · {x.age_clean != null ? Math.floor(x.age_clean) : "—"}</span><span className="sim">{x.similarity?.toFixed(0)}% alike</span></div>
              <div className="name">{x.player}</div>
              <div className="small muted">{eur(x.actual_value_m)}{x.priced_at && `, priced at ${x.priced_at}`}</div>
              {x.alike.length > 0 && <div className="small muted">Most alike in {x.alike.map((a) => NOUN[a.stat] ?? short(a.stat).toLowerCase()).join(", ")}</div>}
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

/** The season stats that say something about the job: a keeper's goals don't. */
const SEASON_STATS: Record<string, string[]> = { GK: ["saves_per90", "psxg_net_per90", "clr_per90", "pass_per90"], DEF: ["tkl_per90", "int_per90", "clr_per90", "pass_per90", "drb_per90", "gls_per90", "ast_per90"] };
// two long headers side by side push the table past a phone screen
const longWord = (c = "") => Math.max(...short(c).split(" ").map((w) => w.length));

function FormCard({ player, unit }: { player: string; unit?: string }) {
  const f = useApi<Row[]>(url(`/players/${enc(player)}/form`));
  if (!f.data || f.data.length === 0) return null;
  const rows = f.data.filter((r) => typeof r.min === "number" && (r.min as number) > 0).slice().reverse();
  if (!rows.length) return null;
  const stats = (SEASON_STATS[unit ?? ""] ?? ["gls_per90", "ast_per90", "xg_per90", "xag_per90", "drb_per90", "pass_per90", "tkl_per90"]).filter((c) => rows.some((r) => r[c] != null)), old = [...rows].reverse();
  const last = (c: string) => old.filter((r) => r[c] != null).pop()?.season, now = rows[0].season, early = stats.filter((c) => last(c) !== now), stops = [...new Set(early.map(last))];
  return (
    <section className="card">
      <h2>Season by season</h2>
      {rows.length > 2 && <div className="sparks">{stats.filter((c) => old.filter((r) => nOf(r, c) != null).length > 1).map((c) => <div key={c}><span className="small muted">{short(c)}</span><Sparkline values={old.map((r) => nOf(r, c))} label={`${label(c)} by season`} width={110} height={34} /></div>)}</div>}
      <DataTable rows={rows.map((r) => ({ ...r, season: season(r.season) }))} cols={["season", "squad", "min", ...stats]} headers={{ season: "Season", min: "Minutes", ...Object.fromEntries(stats.map((c) => [c, short(c)])) }} phoneCols={["season", "min", ...stats.slice(0, longWord(stats[0]) + longWord(stats[1]) < 14 ? 2 : 1)]} caption="Stats by season" />
      <div className="small muted">Every number is per full match (90 minutes played). A season with a mid-season move combines both clubs.{stops.map((s) => ` We only have these up to ${season(s)}: ${early.filter((c) => last(c) === s).map((c) => NOUN[c]).join(", ")}.`)}</div>
    </section>
  );
}

/** The wheel of percentiles, every stat behind it, and where the picked one ranks. */
function StatsCard({ d }: { d: PlayerDetail }) {
  const nav = useNavigate(), dates = useDates(), few = thin(d), p = d.profile, basis = posPlural(p.pos_clean), slices = pizzaSlices(d), path = `/player/${enc(p.player)}`;
  const gk = p.pos_clean === "GK", known = slices.filter((s) => s.pct !== null), judged = known.length > 2 ? known.filter((s) => s.stat !== "saves_per90") : known, best = [...judged].sort((a, b) => b.pct! - a.pct!)[0], can = weakSpots(d), low = [...(gk ? judged : judged.filter((s) => can.has(s.stat)))].sort((a, b) => a.pct! - b.pct!)[0];
  const { v, set } = useUrlState({ stat: "", view: "" }), radar = v.view === "radar", setRadar = (on: boolean) => set({ view: on ? "radar" : "" }), setStat = (s: string) => set({ stat: s });
  const stat = known.some((s) => s.stat === v.stat) ? v.stat : gk && known.some((s) => s.stat === "psxg_net_per90") ? "psxg_net_per90" : best?.stat ?? "";
  const sw = useApi<StudioData>(stat ? url("/studio/data", { player: p.player, stat: [stat], chart: "swarm" }) : null);
  const axes = d.radar.filter((r) => r.percentile != null);
  if (!known.length) return <section className="card"><h2>Every stat</h2><p className="muted" style={{ margin: 0 }}>{tooFew(d)}</p></section>;
  const picked = slices.find((s) => s.stat === stat), n = sw.data?.points?.length ?? 0, mine = sw.data?.points?.find((x) => x.player === p.player)?.x, ahead = sw.data?.points?.filter((x) => mine !== undefined && x.x > mine).length ?? 0;
  return (
    <>
      <div className="grid wide even">
        <PlotCard id="strengths" title="Strengths and weaknesses" note={gk ? "Saves depend on how many shots a keeper faces, so goals prevented is the fairer measure." : undefined} noShare={few} read={`Longer slices are better. ${READ}`} words={slices.map((s) => s.stat)} question={few ? tooFew(d) : `Best at ${NOUN[best.stat]}${low && low !== best ? `, weakest at ${NOUN[low.stat]}` : ""}, against other ${basis}. The numbers are out of 100.`} hook={`${p.player} against every other ${posName(p.pos_clean).toLowerCase()}, in one chart`} from={`${STATS}, per full match`} asOf={dates.career} path={`${path}${radar ? "?view=radar" : ""}`}
          actions={<div className="seg small-seg"><button type="button" className={radar ? "" : "on"} aria-pressed={!radar} onClick={() => setRadar(false)}>Wheel</button><button type="button" className={radar ? "on" : ""} aria-pressed={radar} onClick={() => setRadar(true)}>Radar</button></div>}
          draw={(q) => radar ? <Radar axes={axes.map((r) => short(r.stat))} series={[{ name: p.player, values: axes.map((r) => r.percentile as number) }]} {...q} /> : <Pizza slices={slices} name={p.player} basis={basis} onPick={setStat} {...q} />} />
        <section className="card">
          <div className="chart-head"><div><h2>Every stat</h2><p>{surname(p.player)}'s numbers per full match. Pick one to see what it means and who does it best.</p></div></div>
          <table>
            <thead><tr><th scope="col">Stat</th><th className="num" scope="col">Per match</th><th className="num" scope="col">Out of 100</th></tr></thead>
            <tbody>{slices.map((s) => (
              <tr key={s.stat} className={`pickable ${stat === s.stat ? "selected" : ""}`} onClick={() => setStat(s.stat)}>
                <td><button type="button" className="row-btn" aria-pressed={stat === s.stat}>{statName(s.stat)}</button></td><td className="num">{s.value?.toFixed(2) ?? "—"}</td>
                <td className="num">{s.pct === null ? <span className="muted">{s.value != null ? "not ranked" : few ? "too few minutes" : "not recorded"}</span> : <span className="stat-pct"><span className="mini-bar" aria-hidden="true"><span style={{ left: 0, width: `${s.pct}%`, background: "var(--s1)" }} /></span>{s.pct}</span>}</td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      </div>
      {picked && sw.data?.points && <PlotCard id="rank" title={`${statName(picked.stat)}: where does ${surname(p.player)} rank?`} busy={sw.loading} from={STATS} asOf={dates.career} path={`${path}?stat=${picked.stat}`}
        words={[picked.stat, "per90"]} read="Every dot is one player. The further right, the more they do it. Pick a dot to open that player." question={mine === undefined ? TERMS[picked.stat]?.[1] : `${TERMS[picked.stat]?.[1] ?? ""} ${ahead === 0 ? "Nobody is" : ahead === 1 ? "One player is" : `${ahead} players are`} ahead of ${surname(p.player)}, out of ${n} ${basis} who play enough.`} hook={mine !== undefined ? `${p.player} ranks ${ordinal(ahead + 1)} of ${n} ${basis} for ${NOUN[picked.stat]}` : `Where ${p.player} ranks`}
        draw={(q) => <Swarm points={sw.data!.points!.map((x) => ({ player: x.player, squad: x.squad, x: x.x }))} picked={[p.player]} xLabel={label(sw.data!.stats[0])} xFormat={numTick} onPick={(x) => nav(`/player/${enc(x)}`)} {...q} />} />}
    </>
  );
}
