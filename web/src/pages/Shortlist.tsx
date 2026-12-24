import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { enc, getJson, url, type Compare, type Row } from "../lib/api";
import { eur, pct } from "../lib/format";
import { useShortlist } from "../lib/shortlist";
import { Dumbbell } from "../components/charts";
import DataTable, { downloadCsv } from "../components/DataTable";
import PageHeader from "../components/PageHeader";
import { HeadStats, nOf, PlotCard, plural, PRICES, sOf, useDates } from "../components/pages/bits";
import { EmptyState, Skeleton } from "../components/Status";

const COLS = ["player", "squad", "pos_clean", "age_clean", "contract_years_left", "actual_value_m", "predicted_value_m", "surplus_value_m", "forecast_value_m", "forecast_change_pct"];

/** Full rows for every name. /compare takes four at a time; one bad batch costs only its own players. */
function useRows(names: string[]) {
  const key = names.join("|"), [state, setState] = useState<{ rows: Row[]; missing: string[]; done: boolean }>({ rows: [], missing: [], done: false }), [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    const chunks = Array.from({ length: Math.ceil(names.length / 4) }, (_, i) => names.slice(i * 4, i * 4 + 4));
    const get = (player: string[]) => getJson<Compare>(url("/compare", { player })).then((d) => d.players);
    // a batch fails if one of its names left the database, so then ask for each on its own
    Promise.all(chunks.map((c) => get(c).catch(() => Promise.all(c.map((n) => get([n]).catch(() => [] as Row[]))).then((r) => r.flat())))).then((all) => {
      if (!live) return;
      const rows = all.flat(), found = new Set(rows.map((r) => r.player));
      setState({ rows, missing: names.filter((n) => !found.has(n)), done: true });
    });
    return () => { live = false; };
  }, [key, tries]);                                 // eslint-disable-line react-hooks/exhaustive-deps -- key stands for names
  return { ...state, rows: state.rows.filter((r) => names.includes(sOf(r, "player"))), missing: state.missing.filter((n) => names.includes(n)), retry: () => setTries((n) => n + 1) };
}

export default function Shortlist() {
  const sl = useShortlist(), nav = useNavigate(), dates = useDates();
  const { rows, missing, done, retry } = useRows(sl.list);
  const [picked, setPicked] = useState<string[]>([]), [undo, setUndo] = useState<string[]>([]), [view, setView] = useState<"forecast" | "model">("forecast");
  const chosen = picked.filter((p) => sl.has(p)), sum = (k: string) => rows.reduce((t, r) => t + (nOf(r, k) ?? 0), 0);
  const drop = (ps: string[]) => { sl.remove(ps); setUndo(ps); };
  const undoBar = undo.length > 0 && <div className="notice" role="status">Removed {undo.length === 1 ? undo[0] : plural(undo.length, "player")}. <button type="button" className="btn-sm" onClick={() => { sl.add(undo); setUndo([]); }}>Undo</button></div>;

  if (!sl.list.length) return (
    <>
      <PageHeader title="Shortlist" tone="white" motif="star" finding="Which one do I sign?" />
      {undoBar}
      <EmptyState action={<div className="chips" style={{ justifyContent: "center" }}><Link className="btn" to="/screener">Find underpriced players</Link><Link className="btn ghost" to="/replace">Replace a player</Link></div>}>Save players with ☆ and compare them here.</EmptyState>
    </>
  );

  const target = view === "forecast" ? "forecast_value_m" : "predicted_value_m";
  const drawn = rows.filter((r) => nOf(r, "actual_value_m") !== null && nOf(r, target) !== null).map((r) => ({ name: sOf(r, "player"), sub: sOf(r, "squad"), a: nOf(r, "actual_value_m")!, b: nOf(r, target)! })).sort((x, y) => y.b / y.a - x.b / x.a);
  const best = drawn[0], worst = drawn[drawn.length - 1], blank = rows.length - drawn.length;
  const mover = [...drawn].sort((x, y) => Math.abs(y.b / y.a - 1) - Math.abs(x.b / x.a - 1))[0];
  const change = (r: { a: number; b: number }) => pct((r.b / r.a - 1) * 100);
  const names = chosen.length >= 2 ? chosen : sl.list.slice(0, 4);

  return (
    <>
      <PageHeader title="Shortlist" motif="star" finding={!done ? null : `${plural(sl.list.length, "player")}, ${eur(sum("actual_value_m"))} in total.${best && view === "forecast" && best.b > best.a ? ` ${best.name} is forecast to gain most.` : ""}`}
        actions={<>
          {sl.list.length >= 2 && <button type="button" className="btn" onClick={() => nav(`/compare?${names.map((p) => `player=${enc(p)}`).join("&")}`)}>{chosen.length >= 2 ? `Compare ${chosen.length} ticked` : `Compare ${sl.list.length > 4 ? "the first 4" : names.length === 2 ? "both" : `all ${names.length}`}`}</button>}
          <button type="button" className="btn ghost" disabled={!rows.length} onClick={() => downloadCsv(rows, [...COLS.slice(0, 2), "league", ...COLS.slice(2)], "stattrick_shortlist.csv")}>Download CSV</button>
          <button type="button" className="btn ghost" onClick={() => drop(sl.list)}>Clear all</button>
        </>}>
        {done && rows.length > 0 && <HeadStats items={[{ label: `Price, ${dates.month}`, value: eur(sum("actual_value_m")) }, { label: "Worth on output", value: eur(sum("predicted_value_m")) }, { label: "Forecast in 12 months", value: eur(rows.reduce((t, r) => t + (nOf(r, "forecast_value_m") ?? nOf(r, "actual_value_m") ?? 0), 0)), note: "the current price where there's no forecast" }]} />}
      </PageHeader>
      {undoBar}
      {missing.length > 0 && <div className="notice" role="alert">Couldn't load {missing.join(", ")}. <button type="button" className="btn-sm" onClick={retry}>Try again</button></div>}
      {!done && !rows.length ? <Skeleton height={320} /> : rows.length > 0 && (
        <>
          {best && <PlotCard id="prices" title={view === "forecast" ? "Where each price is heading" : "Price against output"}
            question={view === "forecast" ? (drawn.length > 1 ? `From ${dates.month} to a year later: ${best.name} ${change(best)}, ${worst.name} ${change(worst)}.` : `From ${dates.month} to a year later: ${change(best)}.`) : "From the last known price to what the model thinks the output is worth."}
            hook={view === "forecast" ? `${mover.name}: ${eur(mover.a)} in ${dates.month}, forecast ${eur(mover.b)} a year later` : `${mover.name} costs ${eur(mover.a)}. The model says ${eur(mover.b)}`} from={PRICES} asOf={dates.values} path={`/player/${enc(mover.name)}`}
            note={blank ? `${plural(blank, "player")} left off: no ${view === "forecast" ? "forecast" : "price"}.` : undefined}
            actions={<div className="seg small-seg" role="group" aria-label="Compare the price with"><button type="button" className={view === "forecast" ? "on" : ""} aria-pressed={view === "forecast"} onClick={() => setView("forecast")}>12-month forecast</button><button type="button" className={view === "model" ? "on" : ""} aria-pressed={view === "model"} onClick={() => setView("model")}>Model price</button></div>}
            draw={(p) => <Dumbbell rows={p.width ? drawn.slice(0, 10) : drawn} aLabel={`Price, ${dates.month}`} bLabel={view === "forecast" ? "A year later" : "Model price"} arrow={view === "forecast"} delta={change} onPick={(n) => nav(`/player/${enc(n)}`)} {...p} />} />}
          <section className="card">
            <div className="chart-head"><div><h2>Side by side</h2><p>Tick two to four players to compare them.</p></div></div>
            <DataTable rows={rows} cols={COLS} phoneCols={["player", "actual_value_m", "forecast_change_pct"]} signed={["surplus_value_m", "forecast_change_pct"]} caption="Shortlisted players"
              selected={chosen} onSelect={(p, on) => setPicked(on ? [...chosen, p].slice(-4) : chosen.filter((x) => x !== p))} onRemove={(p) => drop([p])} />
          </section>
        </>
      )}
    </>
  );
}
