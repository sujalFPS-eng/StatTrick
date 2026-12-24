import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { enc, url, useApi, useDebounced, type Meta, type Row, type Screener as S } from "../lib/api";
import { FORECASTS_ON, live } from "../lib/flags";
import { eur, num, pct, posName, posPlural } from "../lib/format";
import { useShortlist } from "../lib/shortlist";
import { useUrlState } from "../lib/urlState";
import { BubbleMap, Dumbbell, eurTick, numTick, surname } from "../components/charts";
import DataTable, { downloadCsv } from "../components/DataTable";
import PageHeader, { SiblingTabs } from "../components/PageHeader";
import { ageOf, clubOf, HeadStats, nOf, PlotCard, plural, PRICES, settled, sOf, useDates } from "../components/pages/bits";
import { Busy, EmptyState, ErrorBox, Skeleton } from "../components/Status";

/** The three ways to rank: field, button, slider label, range, default threshold, axis. */
const MODES = [
  { key: "edge_z", name: "Best bargains", ask: "Smallest bargain score", lo: 0, hi: 4, step: 0.1, start: 1, axis: "Bargain score", tick: numTick, show: (v: number) => num(v, 1), why: "a bigger gap between price and estimate, allowing for how sure we are" },
  { key: "surplus_pct", name: "Gap in %", ask: "Smallest gap", lo: 0, hi: 200, step: 5, start: 20, axis: "Estimate above market price, %", tick: (v: number) => `${numTick(v)}%`, show: (v: number) => pct(v), why: "our estimate is further above the market price, as a share of it" },
  { key: "surplus_value_m", name: "Gap in €", ask: "Smallest gap", lo: 0, hi: 30, step: 1, start: 5, axis: "Estimate minus market price", tick: eurTick, show: (v: number) => eur(v), why: "more euros between the market price and our estimate" },
];
const COLS = live(["player", "squad", "pos_clean", "age_clean", "contract_years_left", "actual_value_m", "predicted_value_m", "edge_z", "surplus_value_m", "forecast_change_pct", "league", "pred_value_low_m", "surplus_pct", "priced_at"]);
/** Blue dots: forecast to rise while forecasts are on, else a market price under the fair range. */
const FLAG = FORECASTS_ON ? { flagLabel: "Forecast to rise" } : { flagLabel: "Cheaper than fair", restLabel: "Fair price" };
const flagged = (r: Row) => (FORECASTS_ON ? (nOf(r, "forecast_change_pct") ?? 0) > 0 : (nOf(r, "actual_value_m") ?? 0) < (nOf(r, "pred_value_low_m") ?? 0));
const START = { rank: "edge_z", max_age: 24, min_score: 1, min_minutes: 1500, max_value: 150, min_contract: 0, only_outside_band: true, only_exact: true, only_rising: false, stayed: true, position: "", league: "" };
type Filters = typeof START;
/** Ready-made searches: each starts from the defaults and changes only what its name says. */
const QUICK: [string, Partial<Filters>][] = [
  ["Young bargains", {}], ["Any age", { max_age: 36 }], ["Under €10M", { max_age: 36, max_value: 10 }], ["Strikers", { max_age: 36, position: "ST" }], ["Wingers", { max_age: 36, position: "WINGER" }],
  ["Centre-backs", { max_age: 36, position: "CB" }], ["Premier League", { max_age: 36, league: "Premier League" }],
];
const isQuick = (f: Filters, q: Partial<Filters>) => (Object.keys(START) as (keyof Filters)[]).every((k) => f[k] === (q[k] ?? START[k]));

export default function Screener() {
  const nav = useNavigate(), dates = useDates(), sl = useShortlist();
  const meta = useApi<Meta>(url("/meta"));
  const { v: f, set: patch, reset, path } = useUrlState<Filters>(START), [more, setMore] = useState(false), [panel, setPanel] = useState(false);
  const set = <K extends keyof Filters>(k: K, v: Filters[K]) => patch({ [k]: v } as Partial<Filters>);
  const m = MODES.find((x) => x.key === f.rank) ?? MODES[0], { rank: _, ...limits } = { ...f, only_rising: FORECASTS_ON && f.only_rising };
  const q = useDebounced(url("/screener", { ...limits, rank_by: m.key, max_value: f.max_value < 150 ? f.max_value : null, position: f.position ? [f.position] : null, league: f.league ? [f.league] : null, limit: 200 }));
  const res = useApi<S>(q), d = res.data;
  // the axis follows the answer on screen, not the button, while the new one loads
  const shown = MODES.find((x) => x.key === d?.rank_by) ?? m;
  const rows = d?.rows ?? [], best = rows[0], ten = rows.slice(0, 10), safe = settled(rows), lead = safe[0], left = f.stayed ? d?.moved ?? 0 : 0;

  const chips: [string, () => void][] = [
    ...(f.position ? [[posPlural(f.position).replace(/^./, (c) => c.toUpperCase()), () => set("position", "")] as [string, () => void]] : []), ...(f.league ? [[f.league, () => set("league", "")] as [string, () => void]] : []),
    ...(f.stayed ? [[`Hide players who moved since ${dates.month}`, () => set("stayed", false)] as [string, () => void]] : []),
    ...(f.max_age < 36 ? [[`${f.max_age} or younger`, () => set("max_age", 36)] as [string, () => void]] : []), ...(f.max_value < 150 ? [[`Up to €${f.max_value}M`, () => set("max_value", 150)] as [string, () => void]] : []),
    ...(f.min_score > m.lo ? [[`${m.key === "edge_z" ? "Bargain score" : "Gap of"} ${m.show(f.min_score)} or more`, () => set("min_score", m.lo)] as [string, () => void]] : []), ...(f.min_minutes > 1500 ? [[`${f.min_minutes.toLocaleString("en-GB")}+ minutes in six seasons`, () => set("min_minutes", 1500)] as [string, () => void]] : []),
    ...(f.min_contract > 0 ? [[`${f.min_contract}+ years on contract`, () => set("min_contract", 0)] as [string, () => void]] : []), ...(f.only_outside_band ? [["Cheaper than fair", () => set("only_outside_band", false)] as [string, () => void]] : []),
    ...(f.only_exact ? [["Only prices we're sure of", () => set("only_exact", false)] as [string, () => void]] : []), ...(limits.only_rising ? [["Forecast to rise", () => set("only_rising", false)] as [string, () => void]] : []),
  ];
  const hidden = [f.min_score > m.lo, f.min_minutes > 1500, f.min_contract > 0, f.only_outside_band, f.only_exact, limits.only_rising].filter(Boolean).length;
  const open = (p: string) => nav(`/player/${enc(p)}`);
  const age = f.max_age < 36 ? `, ${f.max_age} or younger` : "", who = `${f.position ? posPlural(f.position) : "players"}${f.league ? ` in ${f.league === "Premier League" || f.league === "Bundesliga" ? "the " : ""}${f.league}` : ""}${age}`;
  const moves = f.stayed ? left > 0 && `${plural(left, "more player")} fit but ${left === 1 ? "is" : "are"} hidden: they have changed clubs, so the price and the stats don't belong together.` : rows.length > safe.length && `${plural(rows.length - safe.length, "player")} here ${rows.length - safe.length === 1 ? "was" : "were"} priced at a club they have since left.`;
  const title = f.max_age <= 24 && !f.position && !f.league ? "Young and underpriced" : `${f.only_outside_band ? "Underpriced" : "Price gaps:"} ${who}`;

  return (
    <>
      <SiblingTabs group="scouting" />
      <PageHeader title="Find bargains" eyebrow="Players who cost less than their performances suggest" tone="blue" motif="goal"
        finding={res.error ? undefined : !d ? null : !best ? "Nobody matches these filters." : `${plural(d.matched, "player")} ${d.matched === 1 ? "matches" : "match"}. ${sOf(best, "player")} is top of the list: the market says ${eur(best.actual_value_m)}, our estimate is ${eur(best.predicted_value_m)}${best.priced_at ? `, but that price is from their time at ${best.priced_at}` : ""}.`}>
        {d && best && <HeadStats items={[{ label: "Players", value: d.matched, note: d.matched > rows.length ? `the best ${rows.length} are drawn` : "all drawn below" }, { label: "All the gaps together", value: eur(d.combined_edge_m), note: "our estimates minus their prices" }, { label: "Typical age", value: ageOf(d.median_age), note: `${rows.filter(flagged).length} ${FORECASTS_ON ? "forecast to rise" : "cheaper than fair"}` }]} />}
      </PageHeader>

      <section className="card filter-card">
        <div className="quick"><span className="small muted" id="quick">Show me</span>
          <div className="chips" role="group" aria-labelledby="quick">{QUICK.map(([n, x]) => <button key={n} type="button" className={`chip toggle${isQuick(f, x) ? " on" : ""}`} aria-pressed={isQuick(f, x)} onClick={() => patch({ ...START, ...x })}>{n}</button>)}</div>
          <button type="button" className="btn-sm" aria-expanded={panel} aria-controls="filters" onClick={() => setPanel(!panel)}>{panel ? "Hide filters" : `Change filters${chips.length ? ` (${chips.length} on)` : ""}`}</button></div>
        {panel && <div className="stack" id="filters">
        <div className="rank-by"><span className="small muted" id="rank-by">Rank by</span><div className="seg small-seg" role="group" aria-labelledby="rank-by">{MODES.map((x) => <button key={x.key} type="button" className={x === m ? "on" : ""} aria-pressed={x === m} onClick={() => patch({ rank: x.key, min_score: x.start })}>{x.name}</button>)}</div>
          <label className="check"><input type="checkbox" checked={f.stayed} onChange={(e) => set("stayed", e.target.checked)} />Hide players who moved since {dates.month}</label></div>
        <div className="filters">
          <label className="field">Position<select value={f.position} onChange={(e) => set("position", e.target.value)}><option value="">Any position</option>{meta.data?.positions.map((p) => <option key={p} value={p}>{posName(p)}</option>)}</select></label>
          <label className="field">League<select value={f.league} onChange={(e) => set("league", e.target.value)}><option value="">Any league</option>{meta.data?.leagues.map((p) => <option key={p}>{p}</option>)}</select></label>
          <label className="field">Oldest: {f.max_age >= 36 ? "any age" : f.max_age}<input type="range" min={17} max={36} value={f.max_age} onChange={(e) => set("max_age", +e.target.value)} /></label>
          <label className="field">Highest price: {f.max_value >= 150 ? "any" : `€${f.max_value}M`}<input type="range" min={1} max={150} value={f.max_value} onChange={(e) => set("max_value", +e.target.value)} /></label>
          <button type="button" className="btn ghost" aria-expanded={more} onClick={() => setMore(!more)}>{more ? "Fewer filters" : `More filters${hidden ? ` (${hidden} on)` : ""}`}</button>
        </div>
        {more && <div className="filters">
          <label className="field">{m.ask}: {m.show(f.min_score)}<input type="range" min={m.lo} max={m.hi} step={m.step} value={f.min_score} onChange={(e) => set("min_score", +e.target.value)} /></label>
          <label className="field">Minutes in the last six seasons: {f.min_minutes.toLocaleString("en-GB")} or more<input type="range" min={500} max={6000} step={100} value={f.min_minutes} onChange={(e) => set("min_minutes", +e.target.value)} /></label>
          <label className="field">Contract left today: {f.min_contract ? `${f.min_contract}+ years` : "any"}<input type="range" min={0} max={5} step={0.5} value={f.min_contract} onChange={(e) => set("min_contract", +e.target.value)} /></label>
          <label className="check"><input type="checkbox" checked={f.only_outside_band} onChange={(e) => set("only_outside_band", e.target.checked)} />Only cheaper than we'd call fair</label>
          {FORECASTS_ON && <label className="check"><input type="checkbox" checked={f.only_rising} onChange={(e) => set("only_rising", e.target.checked)} />Only forecast to rise</label>}
          <label className="check"><input type="checkbox" checked={f.only_exact} onChange={(e) => set("only_exact", e.target.checked)} />Only prices we're sure belong to the player</label>
        </div>}
        {chips.length > 0 && <div className="chips">{chips.map(([t, off]) => <button key={t} type="button" className="chip removable slim" aria-label={`Remove filter: ${t}`} onClick={off}>{t} <span aria-hidden="true">✕</span></button>)}</div>}
        </div>}
      </section>

      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!d && res.loading && <Skeleton height={460} what="Screening" />}
      {d && !best && <EmptyState action={<button type="button" className="btn" onClick={reset}>Reset the filters</button>}>No players match. Raise the age or price, or lower the smallest gap.</EmptyState>}
      {best && (
        <Busy on={res.loading}>
          <div className="split-7-5 screen">
            <PlotCard id="map" title={title} question={`The higher the dot, the better the bargain: ${shown.why}.`} read="Every dot is one player. Young players sit on the left, bigger dots cost more. Pick a dot to open that player." words={[shown.key, "actual_value_m", "predicted_value_m"]} note={moves} hook={lead ? `${sOf(lead, "player")} costs ${eur(lead.actual_value_m)}. Our estimate: ${eur(lead.predicted_value_m)}` : `${title}: who stands out?`} from={PRICES} asOf={dates.values} path={path}
              draw={(p) => <BubbleMap points={(p.width && lead ? safe : rows).filter((r) => nOf(r, "age_clean") !== null && nOf(r, shown.key) !== null).map((r) => ({ name: sOf(r, "player"), sub: `${clubOf(r)} · ${posName(r.pos_clean)}`, x: nOf(r, "age_clean")!, y: nOf(r, shown.key)!, size: nOf(r, "actual_value_m") ?? 0, flag: flagged(r) }))}
                xLabel="Age" yLabel={shown.axis} yFormat={shown.tick} {...FLAG} corner="Younger, better bargain" onPick={open} {...p} />} />
            <PlotCard id="gaps" className="ten" title={`The ${ten.length > 1 ? `${ten.length} widest` : "widest"} price ${ten.length > 1 ? "gaps" : "gap"}`} question="From the market price to our estimate. The longer the line, the bigger the bargain could be." words={["actual_value_m", "predicted_value_m"]} note={moves} hook={safe.length > 2 ? `Is the market missing ${safe.slice(0, 2).map((r) => surname(sOf(r, "player"))).join(" and ")}? Wide price gaps${f.position ? ` among ${posPlural(f.position)}` : ""}${age}` : lead ? `Is the market missing ${sOf(lead, "player")}?` : `${title}: the widest gaps`} from={PRICES} asOf={dates.values} path={path}
              draw={(p) => <Dumbbell rows={(p.width && lead ? safe.slice(0, 5) : ten).map((r) => ({ name: sOf(r, "player"), sub: clubOf(r, p), a: nOf(r, "actual_value_m")!, b: nOf(r, "predicted_value_m")! }))} aLabel="Market price" bLabel="Our estimate" onPick={open} {...p} />} />
          </div>
          <section className="card">
            <div className="chart-head"><h2>{d!.matched > rows.length ? `Best ${rows.length} of ${d!.matched}` : `All ${rows.length}`}</h2>
              <div className="chart-actions"><button type="button" className="btn-sm" onClick={() => downloadCsv(rows, COLS, "stattrick_bargains.csv")}>Download CSV</button><button type="button" className="btn-sm primary" onClick={() => sl.add(ten.map((r) => sOf(r, "player")))}>☆ Shortlist the top {ten.length}</button></div></div>
            <DataTable rows={rows} cols={COLS} hidden={["league", "pred_value_low_m", "surplus_pct", "priced_at"]} phoneCols={["player", "actual_value_m", "predicted_value_m", shown.key]} signed={["surplus_value_m", "surplus_pct", "forecast_change_pct", "edge_z"]} bars={{ edge_z: 4 }} initialSort={{ col: shown.key, dir: "desc" }} rank caption="Players found" />
          </section>
        </Busy>
      )}
    </>
  );
}
