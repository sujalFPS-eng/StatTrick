import { useEffect } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { enc, url, useApi, type Meta, type Row, type Team as T } from "../lib/api";
import { FORECASTS_ON, live } from "../lib/flags";
import { eur, eurSigned, pct, POS_UNIT, posName, UNITS } from "../lib/format";
import { useUrlState } from "../lib/urlState";
import { ContractRunway, Dumbbell, eurTick, LabelledScatter, PitchMap, POS_SLOT, surname, Swarm, Treemap } from "../components/charts";
import ChartCard from "../components/ChartCard";
import DataTable, { downloadCsv } from "../components/DataTable";
import Sections from "../components/Sections";
import PageHeader, { SiblingTabs } from "../components/PageHeader";
import { ageOf, HeadStats, lastClub, nOf, PlotCard, plural, PRICES, rememberClub, settled, sOf, toneOf, useDates } from "../components/pages/bits";
import { Busy, ErrorBox, Skeleton } from "../components/Status";

const COLS = live(["player", "pos_clean", "age_clean", "contract_years_left", "actual_value_m", "predicted_value_m", "edge_z", "forecast_value_m", "forecast_change_pct", "status_premium_m", "min"]);
const ORDER = ["GK", "DEF", "MID", "ATT"], unitOf = (r: Row) => POS_UNIT[sOf(r, "pos_clean")];

export default function Team() {
  const { club } = useParams(), nav = useNavigate(), dates = useDates();
  const meta = useApi<Meta>(url("/meta"));
  const { v: { active }, set } = useUrlState({ active: true });
  const res = useApi<T>(club ? url(`/clubs/${enc(club)}`, { active_only: active }) : null);
  useEffect(() => { if (club && res.data?.club === club) rememberClub(club); }, [club, res.data]);
  // the API knows "arsenal" and "Hull city" too: carry on under the right name
  const real = res.data && !res.loading && res.data.club !== club ? res.data.club : null;
  if (real) return <Navigate to={{ pathname: `/team/${enc(real)}`, search: window.location.search, hash: window.location.hash }} replace />;
  if (!club) return <Navigate to={`/team/${enc(lastClub())}`} replace />;

  const d = res.data?.club === club ? res.data : null, s = d?.summary, rows = d?.rows ?? [];
  const open = (p: string) => nav(`/player/${enc(p)}`), path = `/team/${enc(club)}${active ? "" : "?active=0"}`;
  const thin = d ? d.thin ?? rows.length < 11 : false, few = plural(s?.players ?? 0, `${club} player`);
  // against clubs at the same price level: our estimates run low for expensive players, so alone every big club looks overpriced
  const level = s?.price_level, gap = level ? -level.difference_m : s ? s.market_value_m - s.performance_value_m : 0;
  const moved = rows.length - settled(rows).length;
  const movedNote = moved > 0 && `${plural(moved, "player")} ${moved === 1 ? "was" : "were"} priced at another club, before joining ${club}.`;
  const finding = res.error ? undefined : !s ? null : !s.players ? "Nobody here has played this season." : thin ? `We only have ${few}, too few to judge the squad.` : 2 * moved >= rows.length ? `${moved} of the ${rows.length} players were priced at another club, so the squad's price says little yet.` : Math.abs(gap) < 0.05 * s.market_value_m ? level ? `The squad performs about as well as others that cost as much.` : "The squad is priced about right: the market price and our estimate nearly agree."
    : level ? `Our estimate is ${eur(Math.abs(gap))} ${gap > 0 ? "lower" : "higher"} than usual for a squad at this price.`
    : gap > 0 ? `The market price is ${eur(gap)} more than the squad's performances suggest.` : `The squad's performances are worth ${eur(-gap)} more than the market price.`;

  const priced = rows.filter((r) => nOf(r, "actual_value_m") !== null && nOf(r, "predicted_value_m") !== null);
  const units = ORDER.map((u) => { const ps = priced.filter((r) => unitOf(r) === u), sum = (k: string) => ps.reduce((t, r) => t + nOf(r, k)!, 0); return { name: UNITS[u], sub: plural(ps.length, "player"), a: sum("actual_value_m"), b: sum("predicted_value_m"), moved: ps.length - settled(ps).length, n: ps.length }; }).filter((u) => u.a > 0);
  const byWidth = [...units].sort((a, b) => Math.abs(b.a - b.b) - Math.abs(a.a - a.b)), widest = byWidth[0], clear = byWidth.find((u) => 2 * u.moved < u.n);       // a video shouldn't rest on prices set at other clubs
  const top = [...priced].sort((a, b) => nOf(b, "actual_value_m")! - nOf(a, "actual_value_m")!), top3 = top.slice(0, 3), share3 = s ? Math.round((top3.reduce((t, r) => t + nOf(r, "actual_value_m")!, 0) / s.market_value_m) * 100) : 0;
  const aged = rows.filter((r) => nOf(r, "age_clean") !== null), prime = aged.filter((r) => { const a = nOf(r, "age_clean")!; return a >= 24 && a < 29; }).length, old = [...aged].sort((a, b) => nOf(b, "age_clean")! - nOf(a, "age_clean")!)[0];
  const known = rows.filter((r) => nOf(r, "contract_years_left") !== null).sort((a, b) => nOf(a, "contract_years_left")! - nOf(b, "contract_years_left")!), unknown = rows.filter((r) => nOf(r, "contract_years_left") === null), soon = known.filter((r) => nOf(r, "contract_years_left")! < 2).length;
  const byGap = [...priced].sort((a, b) => (nOf(b, "predicted_value_m")! - nOf(b, "actual_value_m")!) - (nOf(a, "predicted_value_m")! - nOf(a, "actual_value_m")!)), over = settled(byGap).pop() ?? byGap[byGap.length - 1];
  const names = (rs: Row[]) => rs.map((r) => sOf(r, "player")).join(", ");

  return (
    <>
      <SiblingTabs group="clubs" club={club} />
      <PageHeader title={club} eyebrow="What the squad costs, and what we think it is worth" tone="pitch" motif="box" finding={finding}
        actions={<>
          <label className="field">Club<select value={club} onChange={(e) => nav(`/team/${enc(e.target.value)}${window.location.search}`)}>{(meta.data?.clubs ?? [club]).map((c) => <option key={c}>{c}</option>)}</select></label>
          <label className="check"><input type="checkbox" checked={active} onChange={(e) => set({ active: e.target.checked })} />Played this season only</label>
        </>}>
        {s && <HeadStats items={[
          { label: thin ? "Their price together" : "Market price", value: eur(s.market_value_m), note: thin ? `${few} in our data, not the full squad` : `${s.players} of the ${s.players_in_db} in our data` },
          { label: "Our estimate", value: eur(s.performance_value_m), note: s.market_value_m > 0 ? `${pct((s.performance_value_m / s.market_value_m - 1) * 100)} against the market price${level ? `, ${pct((level.usual_share - 1) * 100)} is usual for ${level.clubs} clubs that cost about as much` : ""}` : undefined },
          { label: "Typical age", value: s.median_age?.toFixed(1) ?? "—", note: old && `Oldest: ${surname(sOf(old, "player"))}, ${ageOf(old.age_clean)}` },
          { label: "Look overpriced", value: s.above_band, note: `${s.below_band} look cheap, ${s.players - s.above_band - s.below_band - (s.unpriced ?? 0)} about right` },
        ]} />}
      </PageHeader>
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!d && !res.error && <Skeleton height={480} />}
      {d && rows.length > 0 && (
        <Busy on={res.loading}>
          <Sections label={`About ${club}`} of={[
            { key: "squad", name: "Squad", ids: ["pitch", "units"], body: <div className="split-2-1">
            <PlotCard id="pitch" noShare={thin} title={thin ? "The players we have" : "The squad on the pitch"} question="Each position's most expensive players first." note={thin ? "Positions are each player's main one on FotMob." : cover(rows)} hook={`${club}'s ${eur(s!.market_value_m)} squad, position by position`} from="FotMob" asOf={dates.values} path={path}
              draw={(p) => <PitchMap mode="squad" players={rows.map((r) => ({ name: sOf(r, "player"), value: nOf(r, "actual_value_m"), slot: sOf(r, "tm_sub_position") || POS_SLOT[sOf(r, "pos_clean")], sub: `${posName(r.pos_clean)}, ${ageOf(r.age_clean)}` }))} onPick={open} {...p} />} />
            <div className="stack">
              {widest && !thin && <PlotCard id="units" title="Which part of the team is overpriced?" words={["actual_value_m", "predicted_value_m"]} question={`Widest gap: ${widest.name.toLowerCase()}, priced ${eur(Math.abs(widest.a - widest.b))} ${widest.a > widest.b ? "above" : "below"} our estimate.`}
                noShare={!clear} note={movedNote} hook={clear ? `${club}'s ${clear.name.toLowerCase()} costs ${eur(clear.a)}. Our estimate: ${eur(clear.b)}` : ""} from={PRICES} asOf={dates.values} path={path} draw={(p) => <Dumbbell log={false} rows={units} aLabel="Market price" bLabel="Our estimate" {...p} />} />}
              <Movers rows={rows} />
            </div>
          </div> },
            { key: "price", name: "Who is worth it", ids: ["players", "money"], body: <>
              {over && <PlotCard id="players" note={movedNote} title="Who is overpriced, who is a bargain" question={`${sOf(over, "player")} costs ${eur(over.actual_value_m)}; our estimate is ${eur(over.predicted_value_m)}.`} read="Every dot is one player. On the line, the market price equals our estimate. Above it the player looks overpriced, below it a bargain." words={["actual_value_m", "predicted_value_m", "pred_value_low_m"]} hook={`${sOf(over, "player")} costs ${eur(over.actual_value_m)}. Our estimate: ${eur(over.predicted_value_m)}`} from={PRICES} asOf={dates.values} path={path}
              draw={(p) => <LabelledScatter points={priced.map((r) => ({ name: sOf(r, "player"), sub: `${posName(r.pos_clean)}, ${ageOf(r.age_clean)}${r.priced_at ? `, priced at ${r.priced_at}` : ""}`, x: nOf(r, "predicted_value_m")!, y: nOf(r, "actual_value_m")!, tone: toneOf(r) }))} labels={[...new Set([byGap[byGap.length - 1], byGap[0], ...top.slice(0, 5), byGap[byGap.length - 2], byGap[1]].filter(Boolean).map((r) => sOf(r, "player")))]}
                diagonal="Price = estimate" sides={["Overpriced", "Underpriced"]} toneLabels={{ under: "Cheaper than fair", fair: "Fair", over: "Dearer than fair" }} xLabel="Our estimate" yLabel="Market price" xFormat={eurTick} yFormat={eurTick} onPick={open} {...p} />} />}
              {!thin && <PlotCard id="money" title="Where the money sits" read="The bigger the box, the higher the player's market price." question={`${names(top3)} ${top3.length > 1 ? "hold" : "holds"} ${share3}% of the squad's market price.`} hook={`${share3}% of ${club}'s squad value sits in ${plural(top3.length, "player")}`} from={PRICES} asOf={dates.values} path={path}
            draw={(p) => <Treemap items={priced.map((r) => ({ name: sOf(r, "player"), group: UNITS[unitOf(r)], value: nOf(r, "actual_value_m")!, tone: (nOf(r, "outside_band") ?? 0) as -1 | 0 | 1, sub: `${posName(r.pos_clean)}, ${ageOf(r.age_clean)}` }))} onPick={open} {...p} />} />}
            </> },
            !thin && { key: "ages", name: "Ages and contracts", ids: ["ages", "contracts"], body: <>
              <PlotCard id="ages" title="How old is each part of the team?" question={`${prime} of ${aged.length} are in the usual peak years, 24 to 28.`} hook={`${prime} of ${club}'s ${aged.length} players are in their peak years`} from="FotMob" asOf={dates.values} path={path}
              draw={(p) => <Swarm rows={ORDER.filter((u) => aged.some((r) => unitOf(r) === u)).map((u) => UNITS[u])} band={{ from: 24, to: 29, label: "Peak years" }} points={aged.map((r) => ({ player: sOf(r, "player"), x: nOf(r, "age_clean")!, size: nOf(r, "actual_value_m"), row: UNITS[unitOf(r)], note: posName(r.pos_clean) }))} xLabel="Age" tipFormat={(v) => String(Math.floor(v))} sizeLabel="market price" sizeFormat={eur} onPick={open} {...p} />} />
              {known.length >= 0.6 * rows.length ? (
            <PlotCard id="contracts" noShare title={`How long is left on their contracts?`} question={`${soon ? `${soon === 1 ? "One player has" : `${soon} players have`} less than two years left` : "Nobody has less than two years left"}, going by contracts on record in ${dates.month}. Deals signed since aren't included.`} hook="" from="FotMob" asOf={dates.values} path={path}
              note={unknown.length ? `Not known: ${names(unknown)}.` : undefined} draw={(p) => <ContractRunway rows={known.map((r) => ({ name: sOf(r, "player"), years: nOf(r, "contract_years_left")!, age: nOf(r, "age_clean") }))} onPick={open} {...p} />} />
          ) : (
            <ChartCard title={`How long is left on their contracts?`} question={known.length ? `Contract dates are known for ${known.length} of ${plural(rows.length, "player")}, too few to draw.` : `No contract dates are known for ${club}.`}>
              {known.length > 0 && <ul className="plain">{known.map((r) => <li key={sOf(r, "player")}><Link to={`/player/${enc(sOf(r, "player"))}`}>{sOf(r, "player")}</Link> {nOf(r, "contract_years_left")!.toFixed(1)} years left</li>)}</ul>}
            </ChartCard>
          )}
            </> },
            { key: "all", name: "Full list", body: <section className="card">
            <div className="chart-head"><h2>{thin ? "The players we have" : "Everyone"}</h2><button type="button" className="btn-sm" onClick={() => downloadCsv(rows, COLS, `stattrick_team_${club}.csv`)}>Download CSV</button></div>
            <DataTable rows={rows} cols={COLS} hidden={["status_premium_m", "min"]} phoneCols={["player", "actual_value_m", "predicted_value_m", FORECASTS_ON ? "forecast_change_pct" : "edge_z"]} signed={["status_premium_m", "edge_z", "forecast_change_pct"]} bars={{ edge_z: 3 }} initialSort={{ col: "actual_value_m", dir: "desc" }} caption={`${club} squad`} />
          </section> },
          ]} />
        </Busy>
      )}
    </>
  );
}

/** "Only one: goalkeeper. Nobody listed: left winger." */
function cover(rows: Row[]) {
  const at = (s: string) => rows.filter((r) => (sOf(r, "tm_sub_position") || POS_SLOT[sOf(r, "pos_clean")]) === s).length;
  const roles = ["Goalkeeper", "Left-Back", "Centre-Back", "Right-Back", "Defensive Midfield", "Central Midfield", "Attacking Midfield", "Left Winger", "Right Winger", "Centre-Forward"], say = (s: string) => s.toLowerCase().replace("midfield", "midfielder").replace("centre-forward", "striker");
  const one = roles.filter((s) => at(s) === 1).map(say), none = roles.filter((s) => !at(s)).map(say);
  return <>{one.length > 0 && <>Only one: <b>{one.join(", ")}</b>. </>}{none.length > 0 && <>Nobody listed as: <b>{none.join(", ")}</b>. </>}Positions are each player's main one on FotMob.</>;
}

/** Names worth a look: the widest price gaps either way, and the forecast when it is on. */
function Movers({ rows }: { rows: Row[] }) {
  const { forecast } = useDates();
  const chg = rows.filter((r) => nOf(r, "forecast_change_pct") !== null).sort((a, b) => nOf(b, "forecast_change_pct")! - nOf(a, "forecast_change_pct")!), up = chg[0], down = chg[chg.length - 1];
  const gap = (r: Row) => (nOf(r, "predicted_value_m") ?? 0) - (nOf(r, "actual_value_m") ?? 0), byEdge = settled(rows).filter((r) => nOf(r, "edge_z") !== null).sort((a, b) => nOf(b, "edge_z")! - nOf(a, "edge_z")!);
  const val = byEdge.find((r) => gap(r) > 0), dear = [...byEdge].reverse().find((r) => gap(r) < 0);
  const line = (what: string, r: Row, v: string, good: boolean) => <li key={what}><span className="small muted">{what}</span><Link to={`/player/${enc(sOf(r, "player"))}`}>{sOf(r, "player")}</Link><b className={good ? "pos" : "neg"}>{v}</b></li>;
  if (!chg.length && !val && !dear) return null;
  return (
    <section className="card">
      <h2>Who to watch</h2>
      <ul className="movers">
        {up && nOf(up, "forecast_change_pct")! > 0 && line("Forecast to rise most", up, pct(up.forecast_change_pct), true)}
        {down && nOf(down, "forecast_change_pct")! < 0 && line("Forecast to fall most", down, pct(down.forecast_change_pct), false)}
        {val && line("Biggest bargain by our estimate", val, eurSigned(gap(val)), true)}
        {dear && line("Costs most above our estimate", dear, eurSigned(gap(dear)), false)}
      </ul>
      <div className="small muted">{chg.length ? `Forecasts are for ${forecast}.` : "The gap between our estimate and the market price."}</div>
    </section>
  );
}
