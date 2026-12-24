import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { enc, getJson, url, type Compare, type Row } from "../lib/api";
import { FORECASTS_ON, live } from "../lib/flags";
import { eur, pct } from "../lib/format";
import { useShortlist } from "../lib/shortlist";
import { useUrlState } from "../lib/urlState";
import { Dumbbell } from "../components/charts";
import DataTable, { downloadCsv } from "../components/DataTable";
import PageHeader from "../components/PageHeader";
import { clubOf, HeadStats, nOf, PlotCard, plural, PRICES, sOf, useDates } from "../components/pages/bits";
import { EmptyState, Skeleton } from "../components/Status";

const COLS = live(["player", "squad", "pos_clean", "age_clean", "contract_years_left", "actual_value_m", "predicted_value_m", "surplus_value_m", "forecast_value_m", "forecast_change_pct"]);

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
  const sl = useShortlist(), nav = useNavigate(), dates = useDates(), [sp] = useSearchParams();
  // a shared link carries its players: the visitor's own list stays as it is until they save these
  const theirs = [...new Set(sp.getAll("player"))].slice(0, 25), shared = theirs.length > 0, list = shared ? theirs : sl.list;
  const { rows, missing, done, retry } = useRows(list);
  const [picked, setPicked] = useState<string[]>([]), [undo, setUndo] = useState<string[]>([]), { v, set } = useUrlState({ view: FORECASTS_ON ? "forecast" : "model" }), view = FORECASTS_ON && v.view !== "model" ? "forecast" : "model", setView = (view: string) => set({ view });
  const chosen = picked.filter((p) => list.includes(p)), sum = (k: string) => rows.reduce((t, r) => t + (nOf(r, k) ?? 0), 0);
  const drop = (ps: string[]) => { sl.remove(ps); setUndo(ps); };
  const undoBar = undo.length > 0 && <div className="notice" role="status">Removed {undo.length === 1 ? undo[0] : plural(undo.length, "player")}. <button type="button" className="btn-sm" onClick={() => { sl.add(undo); setUndo([]); }}>Undo</button></div>;

  if (!list.length) return (
    <>
      <PageHeader title="Shortlist" tone="white" motif="star" eyebrow="Players you saved" finding="Save players you like and compare them in one place." />
      {undoBar}
      <EmptyState action={<div className="chips" style={{ justifyContent: "center" }}><Link className="btn" to="/screener">Find bargains</Link><Link className="btn ghost" to="/replace">Replace a player</Link></div>}>Tap ☆ on any player to save them here.</EmptyState>
    </>
  );

  const target = view === "forecast" ? "forecast_value_m" : "predicted_value_m";
  const drawn = rows.filter((r) => nOf(r, "actual_value_m") !== null && nOf(r, target) !== null).map((r) => ({ name: sOf(r, "player"), sub: clubOf(r), short: clubOf(r, { width: 1 }), from: r.priced_at, a: nOf(r, "actual_value_m")!, b: nOf(r, target)! })).sort((x, y) => y.b / y.a - x.b / x.a);
  const best = drawn[0], worst = drawn[drawn.length - 1], blank = rows.length - drawn.length;
  const still = drawn.filter((r) => !r.from), mover = [...(view === "model" && still.length ? still : drawn)].sort((x, y) => Math.abs(y.b / y.a - 1) - Math.abs(x.b / x.a - 1))[0];
  const change = (r: { a: number; b: number }) => pct((r.b / r.a - 1) * 100);
  const names = chosen.length >= 2 ? chosen : list.slice(0, 4);

  return (
    <>
      <PageHeader title={shared ? "A shared shortlist" : "Shortlist"} motif="star" finding={!done ? null : `${plural(shared ? rows.length : list.length, "player")}, ${eur(sum("actual_value_m"))} in total.${best && view === "forecast" && best.b > best.a ? ` ${best.name} is forecast to gain most.` : ""}`}
        actions={<>
          {list.length >= 2 && <button type="button" className="btn" onClick={() => nav(`/compare?${names.map((p) => `player=${enc(p)}`).join("&")}`)}>{chosen.length >= 2 ? `Compare ${chosen.length} ticked` : `Compare ${list.length > 4 ? "the first 4" : names.length === 2 ? "both" : `all ${names.length}`}`}</button>}
          <button type="button" className="btn ghost" disabled={!rows.length} onClick={() => downloadCsv(rows, [...COLS.slice(0, 2), "league", ...COLS.slice(2)], "stattrick_shortlist.csv")}>Download CSV</button>
          {shared ? <><button type="button" className="btn ghost" onClick={() => { sl.add(rows.map((r) => sOf(r, "player"))); nav("/shortlist"); }}>☆ Save to my shortlist</button>{sl.list.length > 0 && <Link className="btn ghost" to="/shortlist">Open mine</Link>}</> : <button type="button" className="btn ghost" onClick={() => drop(sl.list)}>Clear all</button>}
        </>}>
        {done && rows.length > 0 && <HeadStats items={[{ label: `Market price, ${dates.month}`, value: eur(sum("actual_value_m")) }, { label: "Our estimate", value: eur(sum("predicted_value_m")) }, ...(FORECASTS_ON ? [{ label: `Forecast, ${dates.forecast}`, value: eur(rows.reduce((t, r) => t + (nOf(r, "forecast_value_m") ?? nOf(r, "actual_value_m") ?? 0), 0)), note: "the current price where there's no forecast" }] : [])]} />}
      </PageHeader>
      {undoBar}
      {missing.length > 0 && <div className="notice" role="alert">Couldn't load {missing.join(", ")}. <button type="button" className="btn-sm" onClick={retry}>Try again</button></div>}
      {!done && !rows.length ? <Skeleton height={320} /> : rows.length > 0 && (
        <>
          {best && <PlotCard id="prices" title={view === "forecast" ? "Where each price is heading" : "Market price and our estimate"}
            question={view === "forecast" ? (drawn.length > 1 ? `From ${dates.month} to ${dates.forecast}: ${best.name} ${change(best)}, ${worst.name} ${change(worst)}.` : `From ${dates.month} to ${dates.forecast}: ${change(best)}.`) : "From the last known price to what we think the player's performances are worth."}
            hook={view === "forecast" ? `${mover.name}: ${eur(mover.a)} in ${dates.month}, forecast ${eur(mover.b)} by ${dates.forecast}` : `${mover.name} costs ${eur(mover.a)}. Our estimate: ${eur(mover.b)}`} from={PRICES} asOf={dates.values} path={`/shortlist?${drawn.slice(0, 25).map((r) => `player=${enc(r.name)}`).join("&")}${FORECASTS_ON && view === "model" ? "&view=model" : ""}`}
            note={blank ? `${plural(blank, "player")} left off: no ${view === "forecast" ? "forecast" : "price"}.` : undefined}
            actions={FORECASTS_ON && <div className="seg small-seg" role="group" aria-label="Compare the price with"><button type="button" className={view === "forecast" ? "on" : ""} aria-pressed={view === "forecast"} onClick={() => setView("forecast")}>Forecast</button><button type="button" className={view === "model" ? "on" : ""} aria-pressed={view === "model"} onClick={() => setView("model")}>Our estimate</button></div>}
            draw={(p) => <Dumbbell rows={p.width ? drawn.slice(0, 10).map((r) => ({ ...r, sub: r.short })) : drawn} aLabel={`Price, ${dates.month}`} bLabel={view === "forecast" ? dates.forecast : "Our estimate"} arrow={view === "forecast"} delta={change} onPick={(n) => nav(`/player/${enc(n)}`)} {...p} />} />}
          <section className="card">
            <div className="chart-head"><div><h2>Side by side</h2><p>Tick two to four players to compare them.</p></div></div>
            <DataTable rows={rows} cols={COLS} phoneCols={["player", "actual_value_m", FORECASTS_ON ? "forecast_change_pct" : "predicted_value_m"]} signed={["surplus_value_m", "forecast_change_pct"]} caption={shared ? "Players on this list" : "Shortlisted players"}
              selected={chosen} onSelect={(p, on) => setPicked(on ? [...chosen, p].slice(-4) : chosen.filter((x) => x !== p))} onRemove={shared ? undefined : (p) => drop([p])} />
          </section>
        </>
      )}
    </>
  );
}
