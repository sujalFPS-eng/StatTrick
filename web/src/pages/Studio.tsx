import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { enc, postJson, url, useApi, type ChartType, type Meta, type Row, type StudioData, type StudioSpec } from "../lib/api";
import { eur, label, season, short } from "../lib/format";
import PlayerSearch from "../components/PlayerSearch";
import { SERIES, STAT_GROUP, StudioChart } from "../components/charts";
import ChartCard from "../components/ChartCard";
import DataTable, { downloadCsv } from "../components/DataTable";
import { STATS as FROM, useDates } from "../components/pages/bits";
import { explain, headline } from "../components/share/studioText";
import TryPlayer from "../components/share/TryPlayer";
import { Busy, ErrorBox, Skeleton } from "../components/Status";

const bar = (d: string) => <path d={d} stroke="currentColor" strokeWidth="4" strokeLinecap="round" fill="none" />, thin = (d: string) => <path d={d} stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" fill="none" />;
const dots = (ps: number[][]) => <>{ps.map(([x, y, r = 2.5]) => <circle key={`${x},${y}`} cx={x} cy={y} r={r} fill="currentColor" />)}</>;
const CHARTS: { id: ChartType; name: string; ask: string; icon: ReactNode }[] = [
  { id: "pizza", name: "Pizza", ask: "What are they good at?", icon: <>{thin("M16 16V4A12 12 0 0 1 26.4 22ZM16 16L22 26.4A12 12 0 0 1 9 25ZM16 16L8 16A8 8 0 0 1 12 9.1Z")}</> },
  { id: "butterfly", name: "Head-to-head", ask: "Who is better at what?", icon: <>{bar("M13 7H5M13 16H8M13 25H3")}{bar("M19 7H24M19 16H29M19 25H26")}</> },
  { id: "swarm", name: "Where they rank", ask: "How do they compare with everyone?", icon: dots([[4, 16], [9, 12], [9, 20], [14, 8], [14, 16], [14, 24], [19, 12], [19, 20], [27, 16, 4]]) },
  { id: "scatter", name: "Scatter", ask: "Who does both?", icon: <>{thin("M4 4V28H28")}{dots([[10, 22], [14, 16], [19, 19], [25, 8, 4]])}</> },
  { id: "bar", name: "Bars", ask: "What are the raw numbers?", icon: bar("M4 7H26M4 16H18M4 25H12") },
  { id: "percentile", name: "Percentile bars", ask: "How good is that for the position?", icon: <>{bar("M4 9H24M4 23H16")}{thin("M20 3V29")}</> },
  { id: "line", name: "Seasons", ask: "Are they getting better?", icon: <>{thin("M4 24L12 16L19 19L28 7")}{dots([[4, 24], [12, 16], [19, 19], [28, 7]])}</> },
  { id: "value", name: "Value over time", ask: "What were they worth?", icon: thin("M3 26H9V21H15V13H22V6H29") },
  { id: "radar", name: "Radar", ask: "What shape is their game?", icon: <>{thin("M16 3L28 12L23.5 27H8.5L4 12Z")}{thin("M16 9L22 14L19 21H12L10 14Z")}</> },
];
const EXTRA = ["min", "age_clean", "actual_value_m", "predicted_value_m"];
const GROUPS: [string, string[]][] = [...["Finishing", "Creating", "Defending", "Shot-stopping"].map((g): [string, string[]] => [g, Object.keys(STAT_GROUP).filter((s) => STAT_GROUP[s] === g)]), ["Other", EXTRA]];
const EXAMPLES = ["Head to head Bukayo Saka and Lamine Yamal", "Where does Erling Haaland rank for xG", "Pizza for Pedri", "Cole Palmer goals over the seasons"];
const MAX: Partial<Record<ChartType, number>> = { scatter: 2, line: 1, swarm: 1 };
const READY: { p: string[]; s?: string[]; c: ChartType; title: string }[] = [
  { p: ["Bukayo Saka", "Lamine Yamal"], c: "butterfly", title: "Saka or Yamal: who does what better?" },
  { p: ["Pedri"], c: "pizza", title: "What makes Pedri special?" },
  { p: ["Erling Haaland", "Harry Kane"], s: ["xg_per90"], c: "swarm", title: "Where do Haaland and Kane rank for xG?" },
  { p: ["Lamine Yamal", "Jude Bellingham", "Bukayo Saka"], c: "value", title: "Whose price climbed fastest?" },
  { p: ["Mohamed Salah"], s: ["xag_per90", "xg_per90"], c: "scatter", title: "Which wingers score and create?" },
  { p: ["Cole Palmer"], s: ["gls_per90"], c: "line", title: "Is Palmer still scoring as often?" },
];
const query = (p: string[], s: string[], c: ChartType) => `${[...p.map((x) => `player=${enc(x)}`), ...s.map((x) => `stat=${x}`)].join("&")}&chart=${c}`;

export default function Studio() {
  const [sp, setSp] = useSearchParams(), nav = useNavigate(), dates = useDates();
  const players = sp.getAll("player"), picked = sp.getAll("stat"), chart = (CHARTS.find((c) => c.id === sp.get("chart"))?.id ?? "bar") as ChartType, max = MAX[chart] ?? 15;
  const [text, setText] = useState(""), [busy, setBusy] = useState(false), [notes, setNotes] = useState<string[]>([]), [err, setErr] = useState<string | null>(null);
  const [edit, setEdit] = useState(false);
  const meta = useApi<Meta>(url("/meta")).data;
  const res = useApi<StudioData>(players.length ? url("/studio/data", { player: players, stat: chart === "scatter" && picked.length < 2 ? [] : picked, chart }) : null);
  const d = players.length ? res.data : null, stats = picked.length ? picked : res.loading ? [] : d?.stats ?? [];

  const setSpec = (p: string[], s: string[], c: ChartType, said: string[] = []) => { setNotes(said); setErr(null); setSp(p.length ? query(p, s.slice(0, MAX[c] ?? 15), c) : ""); };
  const ask = async (e?: FormEvent, q = text) => {
    e?.preventDefault();
    if (!q.trim()) return;
    setBusy(true); setErr(null);
    try {
      const spec = await postJson<StudioSpec>("/studio/parse", { text: q });
      if (spec.players.length) setSpec(spec.players, spec.stats, spec.chart, spec.notes); else setNotes(spec.notes);
    } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  const add = (p: string) => !players.includes(p) && setSpec([...players, p], picked, chart === "pizza" && players.length === 1 ? "butterfly" : chart);
  const toggle = (s: string) => setSpec(players, stats.includes(s) ? stats.filter((x) => x !== s) : max === 1 ? [s] : [...stats, s].slice(-max), chart);
  const setType = (c: ChartType) => setSpec(players, c === "line" ? picked.filter((s) => s.endsWith("_per90")) : ["pizza", "butterfly", "radar", "percentile"].includes(c) ? picked.filter((s) => s.endsWith("_per90")).filter((_, __, l) => l.length > 2) : picked, c);
  const said = [...new Set([...notes, ...(d?.notes ?? [])])];

  return (
    <>
      <section className="page-head night studio-head">
        <h1>Chart Studio</h1>
        <p className="finding">Type what you want to see. Every number comes from the StatTrick database.</p>
        <form onSubmit={ask}>
          <label htmlFor="studio-q" className="sr-only">Describe a chart</label>
          <input id="studio-q" className="input studio-input" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="Compare Saka and Yamal on xA and carries" />
          <button className="btn orange" disabled={busy || !text.trim()}>{busy ? "Reading…" : "Draw it"}</button>
        </form>
        <div className="chips">{EXAMPLES.map((x) => <button key={x} type="button" className="chip ghost" disabled={busy} onClick={() => { setText(x); ask(undefined, x); }}>{x}</button>)}</div>
      </section>

      {sp.has("shared") && players.length > 0 && <Swap players={players} onSwap={(ps) => setSpec(ps, picked, chart)} />}
      {err && <ErrorBox error={err} retry={() => ask()} />}
      {said.length > 0 && <div className="notice" role="status">{said.map((n) => <div key={n}>{n}</div>)}</div>}

      {!players.length && (
        <>
          <TryPlayer />
          <h2 className="gallery-title">Or start from one of these</h2>
          <div className="story-grid">{READY.map((r) => <Ready key={r.title} {...r} />)}</div>
        </>
      )}
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {players.length > 0 && !d && res.loading && <section className="card"><Skeleton height={420} what="Drawing" /></section>}
      {d && !d.players.length && <div className="notice">We don't have {players.join(" or ")} in the database. Search for another player below.</div>}
      {d && d.players.length > 0 && (() => {
        const t = tableOf(d), price = d.chart === "value" || d.stats.some((s) => s.endsWith("_m")), asOf = price ? dates.values : d.chart === "line" ? dates.stats : dates.career, from = d.chart === "value" ? "Transfermarkt prices" : price ? "Transfermarkt prices, FBref and Understat stats" : FROM;
        return (
          <Busy on={res.loading}>
            <ChartCard title={headline(d)} question={explain(d)} source={[from, asOf].filter(Boolean).join(" · ")} table={<ChartTable d={d} t={t} />}
                       actions={<button type="button" className="btn-sm" onClick={() => downloadCsv(t.rows, t.cols, "stattrick-chart.csv")}>CSV</button>}
                       share={{ hook: headline(d), source: from, asOf, path: `/studio?${query(d.players, picked, d.chart)}&shared=1`, render: (p) => <StudioChart data={d} {...p} /> }}>
              <StudioChart data={d} onPick={(p) => nav(`/player/${enc(p)}`)} />
            </ChartCard>
          </Busy>
        );
      })()}

      {players.length > 0 && <><button type="button" className="btn ghost edit-chart" aria-expanded={edit} aria-controls="builder" onClick={() => setEdit(!edit)}>{edit ? "Hide the builder" : "Edit chart"}</button>
      <section className={`card builder${edit ? " open" : ""}`} id="builder">
        <h2>Change the chart</h2>
        <div className="type-tiles" role="radiogroup" aria-label="Chart type">
          {CHARTS.map((c) => (
            <button key={c.id} type="button" role="radio" aria-checked={chart === c.id} className={chart === c.id ? "on" : ""} onClick={() => setType(c.id)}>
              <svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true">{c.icon}</svg><b>{c.name}</b><span>{c.ask}</span>
            </button>
          ))}
        </div>
        <div>
          <div className="field">Players ({players.length} of 4)</div>
          <div className="chips">
            {players.map((p, i) => <button key={p} type="button" className="chip removable" aria-label={`Remove ${p}`} onClick={() => setSpec(players.filter((x) => x !== p), picked, chart)}><span aria-hidden="true" className="swatch" style={{ background: SERIES[i] }} />{p} ✕</button>)}
            {players.length < 4 && <PlayerSearch placeholder="Add a player" label="Add a player to the chart" onPick={add} />}
          </div>
        </div>
        {chart === "value" ? <p className="muted">This chart shows the market price, so there is no stat to pick.</p> : (
          <div className="stat-groups">
            {GROUPS.filter(([g]) => g !== "Other" || ["bar", "scatter", "swarm"].includes(chart)).map(([g, ss]) => (
              <div key={g} role="group" aria-label={g}>
                <div className="field">{g}</div>
                <div className="chips">{ss.filter((s) => !meta || EXTRA.includes(s) || meta.stat_columns.includes(s)).map((s) => <button key={s} type="button" aria-pressed={stats.includes(s)} className={`chip toggle${stats.includes(s) ? " on" : ""}`} onClick={() => toggle(s)}>{EXTRA.includes(s) ? label(s) : short(s)}</button>)}</div>
              </div>
            ))}
            <p className="small muted">{max === 1 ? "This chart shows one stat." : max === 2 ? "This chart shows two stats: the first across, the second up." : "Pick as many as you like, up to 15. Per 90 minutes."}</p>
          </div>
        )}
      </section></>}
    </>
  );
}

/** For somebody who arrives from a video: one search and the chart is about their player. */
function Swap({ players, onSwap }: { players: string[]; onSwap: (ps: string[]) => void }) {
  const [out, setOut] = useState(players.length - 1), i = Math.min(out, players.length - 1);
  return (
    <section className="swap-bar" aria-label="Swap in another player">
      <strong>Swap in another player</strong>
      {players.length > 1 && <span className="swap-out">instead of <select aria-label="Player to replace" value={i} onChange={(e) => setOut(+e.target.value)}>{players.map((p, k) => <option key={p} value={k}>{p}</option>)}</select></span>}
      <PlayerSearch placeholder="Type a player's name" label="Swap in another player" onPick={(p) => !players.includes(p) && onSwap(players.map((x, k) => (k === i ? p : x)))} />
    </section>
  );
}

/** A ready-made chart, drawn live. */
function Ready({ p, s = [], c, title }: (typeof READY)[number]) {
  const res = useApi<StudioData>(url("/studio/data", { player: p, stat: s, chart: c })), to = `/studio?${query(p, s, c)}`;
  if (res.error) return null;
  return (
    <ChartCard className="story" title={title} question={res.data ? headline(res.data) : "Drawing…"} actions={<Link className="btn-sm primary" to={to} aria-label={`Open: ${title}`}>Open and change it</Link>}>
      {res.data ? <StudioChart data={res.data} /> : <Skeleton height={300} />}
    </ChartCard>
  );
}

interface Table { cols: string[]; rows: Row[]; headers?: Record<string, string> }
/** The numbers behind the chart; the CSV has all of them. */
function tableOf(d: StudioData): Table {
  if (d.chart === "scatter" || d.chart === "swarm") {
    const [x, y] = d.stats;
    return { cols: ["player", "squad", x, ...(d.chart === "scatter" && y !== x ? [y] : [])], rows: (d.points ?? []).map((p) => ({ player: p.player, squad: p.squad, [x]: p.x, ...(d.chart === "scatter" && y !== x && { [y]: p.y ?? null }) })) };
  }
  if (d.chart === "line" || d.chart === "value") {
    const when = (p: { season?: string; date?: string }) => p.season ?? p.date ?? "", all = [...new Set((d.series ?? []).flatMap((s) => s.points.map(when)))].sort();
    return { cols: ["when", ...d.players], headers: { when: d.chart === "line" ? "Season" : "Date" }, rows: all.map((w) => Object.fromEntries([["when", w], ...(d.series ?? []).map((s) => [s.player, s.points.find((p) => when(p) === w)?.value ?? null])])) };
  }
  const pct = d.stats.filter((s) => (d.rows ?? []).some((r) => r.percentiles[s] != null));
  return { cols: ["player", "squad", ...d.stats, ...pct.map((s) => `${s}_percentile`)], headers: Object.fromEntries(pct.map((s) => [`${s}_percentile`, `${short(s)} percentile`])),
    rows: (d.rows ?? []).map((r) => ({ player: r.player, squad: r.squad, ...Object.fromEntries(d.stats.map((s) => [s, r.values[s]])), ...Object.fromEntries(pct.map((s) => [`${s}_percentile`, r.percentiles[s]])) })) };
}

function ChartTable({ d, t }: { d: StudioData; t: Table }) {
  if (d.chart === "scatter" || d.chart === "swarm") {
    const key = d.stats[d.chart === "scatter" ? 1 : 0], sorted = [...t.rows].sort((a, b) => Number(b[key]) - Number(a[key]));
    const rows = sorted.filter((r, i) => i < 40 || d.players.includes(String(r.player)));
    return <><DataTable {...t} rows={rows} initialSort={{ col: key, dir: "desc" }} selected={d.players} caption={headline(d)} />{rows.length < sorted.length && <p className="small muted">The top 40 of {sorted.length}{d.players.length ? " and the players you picked" : ""}. The CSV has everyone.</p>}</>;
  }
  if (d.chart !== "line" && d.chart !== "value") return <DataTable {...t} caption={headline(d)} />;
  const show = (r: Row, p: string) => { const v = r[p]; return typeof v !== "number" ? "—" : d.chart === "value" ? eur(v) : v.toFixed(2); };
  return <DataTable {...t} caption={headline(d)} initialSort={{ col: "when", dir: "desc" }} render={{ when: (r) => (d.chart === "line" ? season(r.when) : String(r.when)), ...Object.fromEntries(d.players.map((p) => [p, (r: Row) => show(r, p)])) }} />;
}
