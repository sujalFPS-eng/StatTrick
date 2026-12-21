import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { postJson, url, useApi, type ChartType, type Meta, type StudioData, type StudioSpec } from "../lib/api";
import { label, short } from "../lib/format";
import PlayerSearch from "../components/PlayerSearch";
import { PoolScatter, Radar, SERIES, SeasonLines, StatBars } from "../components/charts";
import { downloadCsv } from "../components/DataTable";
import { ErrorBox, Loading } from "../components/Status";

const CHARTS: { id: ChartType; name: string; hint: string }[] = [
  { id: "bar", name: "Bars", hint: "Raw values, one panel per stat" },
  { id: "percentile", name: "Percentiles", hint: "Rank within each player's own position" },
  { id: "radar", name: "Radar", hint: "Percentiles against the first player's position" },
  { id: "scatter", name: "Scatter", hint: "Two stats across the whole position pool" },
  { id: "line", name: "Seasons", hint: "One stat season by season" },
];
const STATS = ["gls_per90", "ast_per90", "xg_per90", "xag_per90", "sh_per90", "sot_per90", "prgc_per90", "prgp_per90",
  "tkl_per90", "int_per90", "clr_per90", "blk_per90", "aer_won_per90", "saves_per90", "psxg_net_per90", "min",
  "age_clean", "actual_value_m", "predicted_value_m"];
const EXAMPLES = [
  "Compare Bukayo Saka and Lamine Yamal on xA, carries and shots on target",
  "Scatter xG against xA for Erling Haaland and Harry Kane",
  "Radar for Declan Rice vs Rodri",
  "Cole Palmer goals per 90 over the seasons",
];
const MAX_STATS: Record<ChartType, number> = { bar: 10, percentile: 10, radar: 10, scatter: 2, line: 1 };

export default function Studio() {
  const [sp, setSp] = useSearchParams();
  const players = sp.getAll("player");
  const stats = sp.getAll("stat");
  const chart = (sp.get("chart") as ChartType) || "bar";
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [notes, setNotes] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [showTable, setShowTable] = useState(false);
  const meta = useApi<Meta>(url("/meta"));

  const setSpec = (p: string[], s: string[], c: ChartType) => {
    const n = new URLSearchParams();
    p.forEach((x) => n.append("player", x));
    s.slice(0, MAX_STATS[c]).forEach((x) => n.append("stat", x));
    n.set("chart", c);
    setSp(n);
  };

  const ask = async (e?: FormEvent, q = text) => {
    e?.preventDefault();
    if (!q.trim()) return;
    setBusy(true); setErr(null);
    try {
      const spec = await postJson<StudioSpec>("/studio/parse", { text: q });
      setNotes(spec.notes);
      if (spec.players.length) setSpec(spec.players, spec.stats, spec.chart);
    } catch (x) {
      setErr((x as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const ready = players.length > 0 && stats.length > 0 && (chart !== "scatter" || stats.length === 2);
  const res = useApi<StudioData>(ready ? url("/studio/data", { player: players, stat: stats, chart }) : null);
  const toggleStat = (s: string) => {
    if (stats.includes(s)) return setSpec(players, stats.filter((x) => x !== s), chart);
    const next = MAX_STATS[chart] === 1 ? [s] : MAX_STATS[chart] === 2 ? [...stats, s].slice(-2) : [...stats, s];
    setSpec(players, next, chart);
  };

  return (
    <>
      <div className="page-title">
        <div>
          <h1>Chart Studio</h1>
          <p>Type what you want to see, or build it by hand. Every number comes straight from the StatTrick database.</p>
        </div>
      </div>

      <section className="card night">
        <form onSubmit={ask} style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <label htmlFor="studio-q" className="sr-only">Describe a chart</label>
          <input id="studio-q" className="input studio-input" value={text} onChange={(e) => setText(e.target.value)} maxLength={500}
                 placeholder="e.g. Compare Saka and Yamal on xA, carries and shots on target" />
          <button className="btn orange" disabled={busy || !text.trim()}>{busy ? "Reading…" : "Draw it"}</button>
        </form>
        <div className="chips">
          {EXAMPLES.map((x) => (
            <button key={x} type="button" className="chip ghost" onClick={() => { setText(x); ask(undefined, x); }}>{x}</button>
          ))}
        </div>
        {meta.data && !meta.data.llm && (
          <p className="small" style={{ opacity: 0.8, margin: 0 }}>Plain-English reading uses built-in rules here; full names and stat words work best.</p>
        )}
      </section>

      {err && <ErrorBox error={err} />}
      {notes.length > 0 && <div className="notice">{notes.map((n) => <div key={n}>{n}</div>)}</div>}

      <section className="card">
        <h2>Builder</h2>
        <div className="seg" role="radiogroup" aria-label="Chart type">
          {CHARTS.map((c) => (
            <button key={c.id} type="button" role="radio" aria-checked={chart === c.id} title={c.hint}
                    className={chart === c.id ? "on" : ""} onClick={() => setSpec(players, stats, c.id)}>{c.name}</button>
          ))}
        </div>
        <p className="small muted" style={{ margin: 0 }}>{CHARTS.find((c) => c.id === chart)?.hint}.
          {chart === "scatter" && " Pick exactly two stats."}{chart === "line" && " Pick one stat."}</p>

        <div className="field">Players (up to 4)</div>
        <div className="chips">
          {players.map((p, i) => (
            <button key={p} type="button" className="chip removable" aria-label={`Remove ${p}`}
                    onClick={() => setSpec(players.filter((x) => x !== p), stats, chart)}>
              <span aria-hidden="true" className="swatch" style={{ background: SERIES[i] }} />{p} ✕
            </button>
          ))}
          {players.length < 4 && (
            <PlayerSearch placeholder="Add a player" label="Add a player to the chart"
                          onPick={(p) => !players.includes(p) && setSpec([...players, p], stats, chart)} />
          )}
        </div>

        <div className="field">Stats</div>
        <div className="chips">
          {STATS.filter((s) => !meta.data || meta.data.stat_columns.includes(s) || ["min", "age_clean", "actual_value_m", "predicted_value_m"].includes(s)).map((s) => (
            <button key={s} type="button" aria-pressed={stats.includes(s)} className={`chip toggle${stats.includes(s) ? " on" : ""}`}
                    onClick={() => toggleStat(s)}>{label(s)}</button>
          ))}
        </div>
      </section>

      {!players.length && <div className="state">Type a request above or add a player to start.</div>}
      {players.length > 0 && !ready && <div className="state">{chart === "scatter" ? "Pick two stats for a scatter." : "Pick at least one stat."}</div>}
      {res.loading && <Loading what="Drawing" />}
      {res.error && <ErrorBox error={res.error} />}
      {res.data && ready && (
        <section className="card">
          <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
            <h2 style={{ margin: 0 }}>{title(res.data)}</h2>
            <div style={{ display: "flex", gap: 8 }}>
              <button type="button" className="btn ghost" onClick={() => setShowTable((v) => !v)}>{showTable ? "Show chart" : "Show table"}</button>
              <button type="button" className="btn ghost" onClick={() => { const t = tableOf(res.data!); downloadCsv(t.rows, t.cols, "stattrick-chart.csv"); }}>Download CSV</button>
            </div>
          </div>
          {showTable ? <ChartTable d={res.data} /> : <ChartView d={res.data} />}
        </section>
      )}
    </>
  );
}

function title(d: StudioData) {
  const names = d.players.map((p) => p.split(" ").slice(-1)[0]).join(" vs ");
  if (d.chart === "scatter") return `${short(d.stats[1])} against ${short(d.stats[0])} · ${(d.positions ?? []).join(", ")} pool`;
  if (d.chart === "line") return `${label(d.stats[0])} by season · ${names}`;
  if (d.chart === "radar") return `${names} · percentiles vs ${d.basis_position}s`;
  if (d.chart === "percentile") return `${names} · percentile in own position`;
  return names;
}

function ChartView({ d }: { d: StudioData }) {
  const rows = d.rows ?? [];
  if (d.chart === "scatter") {
    return <PoolScatter points={d.points ?? []} picked={d.players} pool={(d.positions ?? []).join(", ")} xLabel={label(d.stats[0])} yLabel={label(d.stats[1])} />;
  }
  if (d.chart === "line") {
    return <SeasonLines series={d.series ?? []} statLabel={label(d.stats[0])} />;
  }
  if (d.chart === "radar") {
    return <Radar axes={d.stats.map(short)} series={rows.map((r) => ({ name: r.player, values: d.stats.map((s) => r.percentiles[s] ?? 0) }))} />;
  }
  const pct = d.chart === "percentile";
  return <StatBars mode={pct ? "percentile" : "value"} stats={d.stats.map((s) => ({ key: s, label: label(s) }))}
                   rows={rows.map((r) => ({ player: r.player, values: pct ? r.percentiles : r.values }))} />;
}

function tableOf(d: StudioData): { cols: string[]; rows: Record<string, string | number | null>[] } {
  if (d.chart === "scatter") {
    return { cols: ["player", "squad", d.stats[0], d.stats[1]],
      rows: (d.points ?? []).map((p) => ({ player: p.player, squad: p.squad, [d.stats[0]]: p.x, [d.stats[1]]: p.y })) };
  }
  if (d.chart === "line") {
    const seasons = Array.from(new Set((d.series ?? []).flatMap((s) => s.points.map((p) => p.season)))).sort();
    return { cols: ["season", ...(d.series ?? []).map((s) => s.player)],
      rows: seasons.map((season) => Object.fromEntries([["season", season],
        ...(d.series ?? []).map((s) => [s.player, s.points.find((p) => p.season === season)?.value ?? null])])) };
  }
  return { cols: ["player", "squad", ...d.stats, ...d.stats.map((s) => `${s}_percentile`)],
    rows: (d.rows ?? []).map((r) => ({ player: r.player, squad: r.squad,
      ...Object.fromEntries(d.stats.map((s) => [s, r.values[s]])),
      ...Object.fromEntries(d.stats.map((s) => [`${s}_percentile`, r.percentiles[s]])) })) };
}

function ChartTable({ d }: { d: StudioData }) {
  const t = tableOf(d);
  const rows = d.chart === "scatter" ? t.rows.filter((r) => d.players.includes(String(r.player))).concat(
    t.rows.filter((r) => !d.players.includes(String(r.player))).slice(0, 40)) : t.rows;
  const show = (v: unknown) => (typeof v === "number" ? (Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(2)) : v == null ? "—" : String(v));
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{t.cols.map((c) => <th key={c} scope="col" className={c === "player" || c === "squad" || c === "season" ? "" : "num"}>
          {c.endsWith("_percentile") ? `${short(c.replace("_percentile", ""))} pct` : label(c)}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{t.cols.map((c) => <td key={c} className={typeof r[c] === "number" ? "num" : ""}>{show(r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>
      {d.chart === "scatter" && t.rows.length > rows.length && <p className="small muted">Showing 40 of {t.rows.length - d.players.length} pool players; the CSV has all of them.</p>}
    </div>
  );
}
