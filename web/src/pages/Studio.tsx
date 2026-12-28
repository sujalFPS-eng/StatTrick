import { Fragment, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { enc, postJson, url, useApi, type ChartType, type FieldSpec, type Meta, type Row, type StudioData, type StudioSpec, type TopData, type TopSpec } from "../lib/api";
import { count } from "../lib/count";
import { eur, label, posName, season, short } from "../lib/format";
import { statName } from "../lib/glossary";
import PlayerSearch from "../components/PlayerSearch";
import { HeadlineBars, SERIES, STAT_GROUP, StudioChart, type ChartProps } from "../components/charts";
import ChartCard from "../components/ChartCard";
import Words from "../components/Words";
import DataTable, { downloadCsv } from "../components/DataTable";
import { GK_STATS, plural, STATS as FROM, useDates } from "../components/pages/bits";
import { explain, headline, READING } from "../components/share/studioText";
import TryPlayer from "../components/share/TryPlayer";
import { Busy, EmptyState, ErrorBox, Skeleton } from "../components/Status";

const bar = (d: string) => <path d={d} stroke="currentColor" strokeWidth="4" strokeLinecap="round" fill="none" />, thin = (d: string) => <path d={d} stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" fill="none" />;
const dots = (ps: number[][]) => <>{ps.map(([x, y, r = 2.5]) => <circle key={`${x},${y}`} cx={x} cy={y} r={r} fill="currentColor" />)}</>;
const CHARTS: { id: ChartType; name: string; ask: string; icon: ReactNode }[] = [
  { id: "pizza", name: "Strengths wheel", ask: "What are they good at?", icon: <>{thin("M16 16V4A12 12 0 0 1 26.4 22ZM16 16L22 26.4A12 12 0 0 1 9 25ZM16 16L8 16A8 8 0 0 1 12 9.1Z")}</> },
  { id: "butterfly", name: "Two players", ask: "Who is better at what?", icon: <>{bar("M13 7H5M13 16H8M13 25H3")}{bar("M19 7H24M19 16H29M19 25H26")}</> },
  { id: "swarm", name: "Where they rank", ask: "How do they compare with everyone?", icon: dots([[4, 16], [9, 12], [9, 20], [14, 8], [14, 16], [14, 24], [19, 12], [19, 20], [27, 16, 4]]) },
  { id: "top", name: "Top list", ask: "Who leads the league?", icon: bar("M4 6H28M4 13H22M4 20H17M4 27H11") },
  { id: "scatter", name: "Two stats", ask: "Who is good at both?", icon: <>{thin("M4 4V28H28")}{dots([[10, 22], [14, 16], [19, 19], [25, 8, 4]])}</> },
  { id: "bar", name: "Plain numbers", ask: "How many per match?", icon: bar("M4 7H26M4 16H18M4 25H12") },
  { id: "percentile", name: "Out of 100", ask: "How good for their position?", icon: <>{bar("M4 9H24M4 23H16")}{thin("M20 3V29")}</> },
  { id: "line", name: "Seasons", ask: "Are they getting better?", icon: <>{thin("M4 24L12 16L19 19L28 7")}{dots([[4, 24], [12, 16], [19, 19], [28, 7]])}</> },
  { id: "value", name: "Value over time", ask: "What were they worth?", icon: thin("M3 26H9V21H15V13H22V6H29") },
  { id: "radar", name: "Radar", ask: "What shape is their game?", icon: <>{thin("M16 3L28 12L23.5 27H8.5L4 12Z")}{thin("M16 9L22 14L19 21H12L10 14Z")}</> },
];
const EXTRA = ["min", "age_clean", "actual_value_m", "predicted_value_m"];
const GROUPS: [string, string[]][] = [...["Finishing", "Creating", "Defending", "Shot-stopping"].map((g): [string, string[]] => [g, Object.keys(STAT_GROUP).filter((s) => STAT_GROUP[s] === g)]), ["Other", EXTRA]];
const EXAMPLES = ["Head to head Bukayo Saka and Lamine Yamal", "Where does Erling Haaland rank for shots", "Top 10 scorers in La Liga", "Pedri strengths", "Most underpriced strikers", "xG vs goals in the Premier League", "Cole Palmer goals over the seasons"];
const MAX: Partial<Record<ChartType, number>> = { scatter: 2, line: 1, swarm: 1 };
const READY: { p: string[]; s?: string[]; c: ChartType; title: string }[] = [
  { p: ["Bukayo Saka", "Lamine Yamal"], c: "butterfly", title: "Saka or Yamal: who does what better?" },
  { p: ["Pedri"], c: "pizza", title: "What makes Pedri special?" },
  { p: ["Erling Haaland", "Harry Kane"], s: ["xg_per90"], c: "swarm", title: "Who gets better chances, Haaland or Kane?" },
  { p: ["Lamine Yamal", "Jude Bellingham", "Bukayo Saka"], c: "value", title: "Who costs the most today?" },
  { p: ["Mohamed Salah"], s: ["xag_per90", "xg_per90"], c: "scatter", title: "Which wingers score and create?" },
  { p: ["Cole Palmer"], s: ["gls_per90"], c: "line", title: "Is Palmer still scoring as often?" },
];
const query = (p: string[], s: string[], c: ChartType) => `${[...p.map((x) => `player=${enc(x)}`), ...s.map((x) => `stat=${x}`)].join("&")}&chart=${c}`;

/** The address of a top list, as /studio/data reads it. */
const TEXTS = ["season", "competition", "country", "side"] as const, NUMBERS = ["born_from", "born_to", "over_age", "max_value", "min_value", "contract"] as const;
const topQuery = (t: TopSpec) => {
  const q = new URLSearchParams({ chart: "top", stat: t.stat, basis: t.basis, limit: String(t.limit) });
  t.position.forEach((p) => q.append("position", p));
  for (const k of ["league", "club", "under_age", ...TEXTS, ...NUMBERS] as const) if (t[k]) q.set(k, String(t[k]));
  if (t.order === "asc") q.set("order", "asc");
  return q;
};
const readTop = (sp: URLSearchParams): TopSpec => ({
  stat: sp.get("stat") ?? "goals", basis: sp.get("basis") === "per90" ? "per90" : "season", limit: Number(sp.get("limit")) || 10, position: sp.getAll("position"), league: sp.get("league"), club: sp.get("club"),
  under_age: Number(sp.get("under_age")) || null, order: sp.get("order") === "asc" ? "asc" : "desc", season: sp.get("season"), competition: sp.get("competition") === "ucl" ? "ucl" : null, country: sp.get("country"), side: (["Left", "Right"] as const).find((s) => s === sp.get("side")) ?? null,
  ...Object.fromEntries(NUMBERS.map((k) => [k, Number(sp.get(k)) || null])),
});
/** A scatter of everyone in a league, a club or a position. */
const fieldQuery = (stats: string[], f: FieldSpec) => { const q = new URLSearchParams({ chart: "scatter" }); stats.forEach((s) => q.append("stat", s)); f.position.forEach((p) => q.append("position", p)); if (f.league) q.set("league", f.league); if (f.club) q.set("club", f.club); return q.toString(); };
type Suggestion = NonNullable<StudioSpec["suggestions"]>[number];

export default function Studio() {
  const [sp, setSp] = useSearchParams(), nav = useNavigate(), dates = useDates();
  const asked = CHARTS.find((c) => c.id === sp.get("chart"))?.id ?? "bar", isTop = asked === "top", players = isTop ? [] : sp.getAll("player"), picked = sp.getAll("stat"), chart = asked as ChartType, max = MAX[chart] ?? 18;
  const [text, setText] = useState(""), [busy, setBusy] = useState(false), [notes, setNotes] = useState<string[]>([]), [err, setErr] = useState<string | null>(null), [unsure, setUnsure] = useState<Suggestion[]>([]);
  const [edit, setEdit] = useState(false), [go, setGo] = useState<NonNullable<StudioSpec["go"]>>([]);
  const isField = !players.length && chart === "scatter" && picked.length > 1;
  const meta = useApi<Meta>(url("/meta")).data, shared = sp.has("shared") && (players.length > 0 || isTop || isField);
  const res = useApi<StudioData>(players.length ? url("/studio/data", { player: players, stat: chart === "scatter" && picked.length < 2 ? [] : picked, chart }) : null);
  const d = players.length ? res.data : null, stats = picked.length ? picked : res.loading ? [] : d?.stats ?? [];

  // a visitor from a video keeps the chart first and the swap bar, however often they swap
  const open = (q: string, said: string[] = [], replace = false) => { setNotes(said); setErr(null); setUnsure([]); setGo([]); setSp(q && sp.has("shared") ? `${q}&shared=1` : q, { replace }); if (q) count("chart"); };
  const setSpec = (p: string[], s: string[], c: ChartType, said: string[] = [], replace = false) => open(p.length ? query(p, s.slice(0, MAX[c] ?? 18), c) : "", said, replace);
  const ask = async (e?: FormEvent, q = text, replace = false) => {
    e?.preventDefault();
    if (!q.trim()) return;
    setBusy(true); setErr(null); setUnsure([]); setGo([]);
    try {
      const spec = await postJson<StudioSpec>("/studio/parse", { text: q });
      if (spec.chart === "top" && spec.top) open(topQuery(spec.top).toString(), spec.notes, replace);
      else if (spec.field) open(fieldQuery(spec.stats, spec.field), spec.notes, replace);
      else if (spec.players.length) setSpec(spec.players, spec.stats, spec.chart, spec.notes, replace);
      else open("", spec.notes, replace);                       // the last chart doesn't answer this question
      setGo(spec.go ?? []);
      setUnsure((spec.suggestions ?? []).filter((x) => x.options.some((o) => o !== x.picked)));
    } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  // a question typed on the home page comes along in the address; its chart takes its place there, so Back leads home
  const brought = sp.get("ask"), asking = useRef("");
  useEffect(() => { if (!brought) asking.current = ""; else if (asking.current !== brought) { asking.current = brought; setText(brought); ask(undefined, brought, true); } }, [brought]);      // eslint-disable-line react-hooks/exhaustive-deps
  const settle = (s: Suggestion, name: string) => {
    if (s.picked) { setSpec(players.map((p) => (p === s.picked ? name : p)), picked, chart); return; }
    const at = text.toLowerCase().indexOf(s.typed.toLowerCase());
    if (at < 0) { setSpec([...players, name], picked, chart); return; }
    const full = text.slice(0, at) + name + text.slice(at + s.typed.length);          // the same request with the full name in it
    setText(full); ask(undefined, full);
  };
  const add = (p: string) => !players.includes(p) && setSpec([...players, p], picked, chart === "pizza" && players.length === 1 ? "butterfly" : chart);
  const toggle = (s: string) => setSpec(players, stats.includes(s) ? stats.filter((x) => x !== s) : max === 1 ? [s] : [...stats, s].slice(-max), chart);
  const setType = (c: ChartType) => (c === "top" ? open(topQuery({ ...readTop(new URLSearchParams()), ...(stats[0]?.endsWith("_per90") && { stat: stats[0], basis: "per90" }) }).toString())
    : setSpec(players, c === "line" ? picked.filter((s) => s.endsWith("_per90")) : ["pizza", "butterfly", "radar", "percentile"].includes(c) ? picked.filter((s) => s.endsWith("_per90")).filter((_, __, l) => l.length > 2) : picked, c));
  const said = [...new Set([...notes, ...(d?.notes ?? [])])].filter((n) => !unsure.some((s) => s.picked && n.includes(`to mean ${s.picked}`))), keepers = d?.basis_position === "GK" && !!d.rows?.every((r) => r.pos_clean === "GK");

  const prompt = (
    <section className="page-head night studio-head" key="prompt">
      {shared ? <h2>Or ask for something else</h2> : <h1>Chart Studio</h1>}
      <p className="finding">Type a question about any player in the top five leagues and get a chart. No numbers knowledge needed.</p>
      <form onSubmit={ask}>
        <label htmlFor="studio-q" className="sr-only">Describe a chart</label>
        <input id="studio-q" className="input studio-input" value={text} onChange={(e) => setText(e.target.value)} maxLength={500} placeholder="Compare Saka and Yamal on goals and assists" />
        <button className="btn orange" disabled={busy || !text.trim()}>{busy ? "Reading…" : "Draw it"}</button>
      </form>
      <div className="chips">{EXAMPLES.map((x) => <button key={x} type="button" className="chip ghost" disabled={busy} onClick={() => { setText(x); ask(undefined, x); }}>{x}</button>)}</div>
    </section>
  );
  const answers = (
    <Fragment key="answers">
      {err && <ErrorBox error={err} retry={() => ask()} />}
      {unsure.map((s) => (
        <section key={s.typed} className="card mean" role="status">
          <p>{s.picked ? <>We read "{s.typed}" as <b>{s.picked}</b>. Meant someone else?</> : <><b>Did you mean</b> one of these by "{s.typed}"?</>}</p>
          <div className="chips">{s.options.filter((o) => o !== s.picked).map((o) => <button key={o} type="button" className="chip toggle" disabled={busy} onClick={() => settle(s, o)}>{o}</button>)}</div>
        </section>
      ))}
      {said.length > 0 && <div className="notice" role="status">{said.map((n) => <div key={n}>{n}</div>)}{go.length > 0 && <div className="chips" style={{ marginTop: 10 }}>{go.map((g) => <Link key={g.to} className="btn-sm primary" to={g.to}>{g.label}</Link>)}</div>}</div>}
    </Fragment>
  );
  const drawing = (
    <Fragment key="drawing">
      {isTop && <Top spec={readTop(sp)} meta={meta} onChange={(t) => open(topQuery(t).toString())} onPlayer={(p) => setSpec([p], [], "pizza")} />}
      {isField && <Field stats={picked} spec={{ league: sp.get("league"), club: sp.get("club"), position: sp.getAll("position") }} meta={meta} onChange={(f, s = picked) => open(fieldQuery(s, f))} onPlayer={(p) => setSpec([p], picked, "scatter")} />}
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {players.length > 0 && !d && res.loading && <section className="card"><Skeleton height={420} what="Drawing" /></section>}
      {d && !d.players.length && !res.loading && <div className="notice">We don't have {players.join(" or ")}. Search for another player below.</div>}
      {d && d.players.length > 0 && (() => {
        const t = tableOf(d), price = d.chart === "value" || d.stats.some((s) => s.endsWith("_m")), asOf = price ? dates.values : d.chart === "line" ? dates.stats : dates.career, from = d.chart === "value" ? "FotMob and Transfermarkt prices" : price ? "FotMob and Transfermarkt prices, FotMob, FBref and Understat stats" : FROM;
        return (
          <Busy on={res.loading}>
            <ChartCard title={headline(d)} question={explain(d)} read={READING[d.chart]} words={[["line", "bar", "swarm", "scatter"].includes(d.chart) ? "per90" : "rank100", ...d.stats]} source={[from, asOf].filter(Boolean).join(" · ")} table={<ChartTable d={d} t={t} />}
                       actions={<button type="button" className="btn-sm" onClick={() => downloadCsv(t.rows, t.cols, "stattrick-chart.csv")}>CSV</button>}
                       share={{ hook: headline(d), source: from, asOf, path: `/studio?${query(d.players, picked, d.chart)}&shared=1`, render: (p) => <StudioChart data={d} {...p} /> }}>
              <StudioChart data={d} onPick={(p) => nav(`/player/${enc(p)}`)} />
            </ChartCard>
          </Busy>
        );
      })()}
      {shared && players.length > 0 && <Swap players={d?.players.length === players.length ? d.players : players} onSwap={(ps) => setSpec(ps, picked, chart)} />}
    </Fragment>
  );

  return (
    <>
      {shared ? [drawing, answers, prompt] : [prompt, answers, drawing]}
      {brought && busy && <section className="card"><Skeleton height={420} what="Drawing" /></section>}
      {!players.length && !isTop && !isField && !brought && (
        <>
          <TryPlayer />
          <h2 className="gallery-title">Or start from one of these</h2>
          <div className="story-grid"><ReadyTop />{READY.map((r) => <Ready key={r.title} {...r} />)}</div>
        </>
      )}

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
            {GROUPS.filter(([, ss]) => !keepers || ss.some((s) => GK_STATS.includes(s) || EXTRA.includes(s))).filter(([g]) => g !== "Other" || ["bar", "scatter", "swarm"].includes(chart)).map(([g, ss]) => (
              <div key={g} role="group" aria-label={g}>
                <div className="field">{g}</div>
                <div className="chips">{ss.filter((s) => !keepers || GK_STATS.includes(s) || EXTRA.includes(s)).filter((s) => !meta || EXTRA.includes(s) || meta.stat_columns.includes(s)).map((s) => <button key={s} type="button" aria-pressed={stats.includes(s)} className={`chip toggle${stats.includes(s) ? " on" : ""}`} onClick={() => toggle(s)}>{EXTRA.includes(s) ? label(s) : short(s)}</button>)}</div>
              </div>
            ))}
            <p className="small muted">{max === 1 ? "This chart shows one stat." : max === 2 ? "This chart shows two stats: the first across, the second up." : "Pick as many as you like, up to 18. Numbers are per full match."}</p>
            <Words title="What the stats mean" of={GROUPS.slice(0, keepers ? 4 : 3).flatMap(([, ss]) => ss).filter((s) => !keepers || GK_STATS.includes(s))} />
          </div>
        )}
      </section></>}
    </>
  );
}

/** Two stats for everyone in one place: who is good at both. */
function Field({ stats, spec, meta, onChange, onPlayer }: { stats: string[]; spec: FieldSpec; meta: Meta | null; onChange: (f: FieldSpec, stats?: string[]) => void; onPlayer: (p: string) => void }) {
  const nav = useNavigate(), dates = useDates(), q = fieldQuery(stats, spec), res = useApi<StudioData>(`${url("/studio/data")}?${q}`), d = res.data?.scope ? res.data : null;
  const can = [...Object.keys(STAT_GROUP).filter((s) => !meta || meta.stat_columns.includes(s)), "actual_value_m", "age_clean"], pick = (i: number, s: string) => onChange(spec, stats.map((x, k) => (k === i ? s : x)));
  return (
    <>
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!d && !res.error && <section className="card"><Skeleton height={420} what="Drawing" /></section>}
      {d && <Busy on={res.loading}>
        {d.notes.length > 0 && <div className="notice" role="status">{d.notes.map((n) => <div key={n}>{n}</div>)}</div>}
        {!d.points?.length ? <EmptyState>Nobody matches. Try another league or position.</EmptyState> : (() => {
          const t = tableOf(d);
          return <ChartCard title={headline(d)} question={explain(d)} read={READING.scatter} words={["per90", ...d.stats]} source={[FROM, dates.career].filter(Boolean).join(" · ")} table={<ChartTable d={d} t={t} />}
            actions={<button type="button" className="btn-sm" onClick={() => downloadCsv(t.rows, t.cols, "stattrick-chart.csv")}>CSV</button>}
            share={{ hook: headline(d), source: FROM, asOf: dates.career, path: `/studio?${q}&shared=1`, render: (p) => <StudioChart data={d} {...p} /> }}>
            <StudioChart data={d} onPick={(p) => nav(`/player/${enc(p)}`)} />
          </ChartCard>;
        })()}
      </Busy>}
      <section className="card">
        <h2>Change the chart</h2>
        <div className="filters">
          {(["Across", "Up"] as const).map((name, i) => <label key={name} className="field">{name}<select value={stats[i]} onChange={(e) => pick(i, e.target.value)}>{can.filter((s) => s === stats[i] || s !== stats[1 - i]).map((s) => <option key={s} value={s}>{EXTRA.includes(s) ? label(s) : statName(s)}</option>)}</select></label>)}
          <label className="field">League<select value={spec.club ? "" : spec.league ?? ""} onChange={(e) => onChange({ ...spec, league: e.target.value || null, club: null })}><option value="">{spec.club ?? "All five leagues"}</option>{meta?.leagues.map((l) => <option key={l}>{l}</option>)}</select></label>
          <label className="field">Position<select value={spec.position.length === 1 ? spec.position[0] : spec.position.length ? "several" : ""} onChange={(e) => onChange({ ...spec, position: e.target.value ? [e.target.value] : [] })}><option value="">Any position</option>{spec.position.length > 1 && <option value="several" disabled>{spec.position.map(posName).join(", ")}</option>}{meta?.positions.map((p) => <option key={p} value={p}>{posName(p)}</option>)}</select></label>
        </div>
        {spec.club && <div className="chips"><button type="button" className="chip removable slim" aria-label={`Remove: ${spec.club}`} onClick={() => onChange({ ...spec, club: null })}>{spec.club} only <span aria-hidden="true">✕</span></button></div>}
        <div className="field find">Pick out one player<PlayerSearch placeholder="Type a player's name" label="Pick out one player" onPick={onPlayer} /></div>
      </section>
    </>
  );
}

/** One ranked list with its own controls: who leads for what, where and among whom. */
const SEASON: [string, string][] = [["goals", "Goals"], ["assists", "Assists"], ["g_plus_a", "Goals + assists"], ["xg", "Expected goals (xG)"], ["xa", "Expected assists (xA)"], ["shots", "Shots"], ["chances", "Chances created"], ["dribbles", "Dribbles completed"], ["passes", "Passes completed"], ["long_passes", "Long passes"], ["recoveries", "Balls won back"], ["high_wins", "Balls won high up"], ["over_xg", "Goals above expected"], ["tackles", "Tackles"], ["interceptions", "Interceptions"], ["clearances", "Clearances"],
  ["yellow_cards", "Yellow cards"], ["red_cards", "Red cards"], ["cards", "Yellow and red cards"], ["saves", "Saves"], ["clean_sheets", "Clean sheets"]];
/** The per-match stat whose explanation in the glossary also fits the season total. */
const WORD: Record<string, string> = { goals: "gls_per90", assists: "ast_per90", xg: "xg_per90", xa: "xag_per90", shots: "sh_per90", shots_on_target: "sot_per90", tackles: "tkl_per90", interceptions: "int_per90", clearances: "clr_per90", blocks: "blk_per90", saves: "saves_per90", goals_prevented: "psxg_net_per90", passes: "pass_per90", long_passes: "long_per90", recoveries: "rec_per90", high_wins: "press_per90", dribbles: "drb_per90" };
const years = (s: string) => `${s.slice(0, 4)}-${s.slice(-2)}`;
/** The conditions that have no control of their own, as chips to take off. */
const extras = (t: TopSpec): [string, Partial<TopSpec>][] => [
  ...(t.club ? [[`${t.club} only`, { club: null }] as [string, Partial<TopSpec>]] : []),
  ...(t.country ? [[`From ${t.country}`, { country: null }] as [string, Partial<TopSpec>]] : []),
  ...(t.born_from || t.born_to ? [[t.born_from === t.born_to ? `Born in ${t.born_from}` : `Born ${t.born_from ? `${t.born_from} or later` : ""}${t.born_from && t.born_to ? ", " : ""}${t.born_to ? `${t.born_to} or earlier` : ""}`, { born_from: null, born_to: null }] as [string, Partial<TopSpec>]] : []),
  ...(t.over_age ? [[t.under_age ? `Aged ${t.over_age}${t.under_age - t.over_age > 1 ? ` to ${t.under_age - 1}` : ""}` : `Aged ${t.over_age} or older`, { over_age: null, under_age: null }] as [string, Partial<TopSpec>]] : []),
  ...(t.max_value || t.min_value ? [[`Worth ${t.min_value ? `${eur(t.min_value)} ` : ""}${t.min_value && t.max_value ? "to " : t.min_value ? "or more" : "up to "}${t.max_value ? eur(t.max_value) : ""}`, { max_value: null, min_value: null }] as [string, Partial<TopSpec>]] : []),
  ...(t.contract ? [[`Contract until ${t.contract}`, { contract: null }] as [string, Partial<TopSpec>]] : []),
  ...(t.side ? [[`${t.side} side only`, { side: null }] as [string, Partial<TopSpec>]] : []),
  ...(t.order === "asc" ? [["Lowest first", { order: "desc" }] as [string, Partial<TopSpec>]] : []),
];
const showTop = (stat: string, v: number) => (stat === "edge_z" ? v.toFixed(1).replace("-", "−") : stat.endsWith("_m") ? eur(v) : stat.endsWith("_per90") ? v.toFixed(2) : stat === "over_xg" ? `${v > 0 ? "+" : ""}${v.toFixed(1).replace("-", "−")}` : Number.isInteger(v) ? String(v) : v.toFixed(1));
const topUrl = (t: TopSpec) => `${url("/studio/data")}?${topQuery(t)}`;
/** Stats that go below zero: the bars show the size, the numbers keep their sign. */
const signed = (d: TopData) => ["edge_z", "over_xg"].includes(d.stats[0]);
const topBars = (d: TopData, p: ChartProps, onPick?: (n: string) => void) => <HeadlineBars rows={d.rows.map((r) => ({ name: r.player, sub: r.squad, value: signed(d) ? Math.abs(r.value) : r.value, pick: r.linked ? r.player : undefined }))} valueLabel={d.stat_label} format={(v) => showTop(d.stats[0], signed(d) && d.rows[0].value < 0 ? -v : v)} highlight={d.rows.slice(0, 1).map((r) => r.player)} onPick={onPick} {...p} />;

function Top({ spec, meta, onChange, onPlayer }: { spec: TopSpec; meta: Meta | null; onChange: (t: TopSpec) => void; onPlayer: (p: string) => void }) {
  const nav = useNavigate(), dates = useDates(), res = useApi<TopData>(topUrl(spec)), d = res.data?.chart === "top" ? res.data : null, set = (x: Partial<TopSpec>) => onChange({ ...spec, ...x });
  const bargain = spec.stat === "edge_z", price = spec.stat.endsWith("_m") || bargain, age = spec.stat === "age_clean", old = !!spec.season && !d?.source?.startsWith(spec.season);   // a finished season
  const asOf = !d ? undefined : price ? dates.values : d.basis === "season" ? (old ? undefined : dates.stats) : dates.career, from = bargain ? "FotMob and Transfermarkt prices against our estimates" : price ? "FotMob and Transfermarkt, averaged" : age ? "FotMob" : d?.basis === "season" ? `${old ? `${years(spec.season!)}, ` : ""}${spec.competition ? "Champions League" : "league"} games only, FotMob stats`.replace(/^l/, "L") : FROM;
  const totals = SEASON.some(([k]) => k === spec.stat) || spec.basis === "season";
  const table = d ? { rows: d.rows.map((r) => ({ player: r.player, squad: r.squad, value: r.value, minutes: r.minutes ?? null })), cols: ["player", "squad", "value", "minutes"], headers: { value: d.stat_label, minutes: "Minutes" } } : null;
  const per90 = Object.keys(STAT_GROUP).filter((s) => !meta || meta.stat_columns.includes(s));
  return (
    <>
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!d && !res.error && <section className="card"><Skeleton height={420} what="Drawing" /></section>}
      {d && (
        <Busy on={res.loading}>
          {d.notes.length > 0 && <div className="notice" role="status">{d.notes.map((n) => <div key={n}>{n}</div>)}</div>}
          {!d.rows.length ? <EmptyState>Nobody matches. Try another league, position or age.</EmptyState> : (
            <ChartCard title={d.title} words={[WORD[spec.stat] ?? spec.stat, ...(d.basis === "per90" && !price && !age ? ["per90"] : [])]} question={`${d.stat_label}${d.basis === "per90" && !price && !age ? ", among players with enough minutes" : ""}. ${plural(d.rows.length, "player")} shown.`} source={[from, asOf].filter(Boolean).join(" · ")} table={<DataTable {...table!} rank caption={d.title} render={{ value: (r) => showTop(spec.stat, r.value as number), player: (r) => (d.rows.find((x) => x.player === r.player)?.linked ? undefined : r.player) }} />}
                       actions={<button type="button" className="btn-sm" onClick={() => downloadCsv(table!.rows, table!.cols, "stattrick-top.csv")}>CSV</button>}
                       share={{ hook: d.title, source: from, asOf, path: `/studio?${topQuery(spec)}&shared=1`, render: (p) => topBars(d, p) }}>
              {topBars(d, {}, (n) => d.rows.find((r) => r.player === n)?.linked && nav(`/player/${enc(n)}`))}
            </ChartCard>
          )}
        </Busy>
      )}
      <section className="card">
        <h2>Change the list</h2>
        <div className="filters">
          <label className="field">Stat<select value={spec.stat} onChange={(e) => set({ stat: e.target.value, order: "desc", ...(SEASON.some(([k]) => k === e.target.value) ? { basis: "season" } : { basis: "per90", season: null, competition: null }) })}>
            <optgroup label="One season, totals">{[...SEASON, ...(totals && !SEASON.some(([k]) => k === spec.stat) ? [[spec.stat, statName(WORD[spec.stat] ?? spec.stat)]] : [])].map(([k, n]) => <option key={k} value={k}>{n}</option>)}</optgroup>
            <optgroup label="Per full match, recent seasons count more">{per90.map((k) => <option key={k} value={k}>{statName(k)}</option>)}</optgroup>
            <optgroup label="Price and age"><option value="actual_value_m">Market price</option><option value="edge_z">Bargain score</option><option value="age_clean">Age</option></optgroup>
          </select></label>
          {totals && (d?.seasons?.length ?? 0) > 1 && <label className="field">Season<select value={spec.season ?? ""} onChange={(e) => set({ season: e.target.value || null })}><option value="">This season</option>{d!.seasons!.filter((s) => s !== meta?.current_season || s === spec.season).map((s) => <option key={s} value={s}>{years(s)}</option>)}</select></label>}
          <label className="field">Competition<select value={spec.competition ?? spec.league ?? ""} onChange={(e) => set(e.target.value === "ucl" ? { competition: "ucl", league: null, club: null } : { competition: null, league: e.target.value || null, club: null })}><option value="">All five leagues</option>{meta?.leagues.map((l) => <option key={l}>{l}</option>)}{totals && <option value="ucl">Champions League</option>}</select></label>
          <label className="field">Position<select value={spec.position.length === 1 ? spec.position[0] : spec.position.length ? "several" : ""} onChange={(e) => set({ position: e.target.value ? [e.target.value] : [], side: null })}><option value="">Any position</option>{spec.position.length > 1 && <option value="several" disabled>{spec.position.map(posName).join(", ")}</option>}{meta?.positions.map((p) => <option key={p} value={p}>{posName(p)}</option>)}</select></label>
          <label className="field">Age<select value={spec.under_age ?? ""} onChange={(e) => set({ under_age: +e.target.value || null })}><option value="">Any age</option>{[...new Set([...(spec.under_age ? [spec.under_age] : []), 19, 21, 23, 25])].sort().map((a) => <option key={a} value={a}>Under {a}</option>)}</select></label>
          <label className="field">How many<select value={spec.limit} onChange={(e) => set({ limit: +e.target.value })}>{[...new Set([spec.limit, 5, 10, 15, 20])].sort((a, b) => a - b).map((n) => <option key={n} value={n}>Top {n}</option>)}</select></label>
        </div>
        {extras(spec).length > 0 && <div className="chips">{extras(spec).map(([name, off]) => <button key={name} type="button" className="chip removable slim" aria-label={`Remove: ${name}`} onClick={() => set(off)}>{name} <span aria-hidden="true">✕</span></button>)}</div>}
        <div className="field find">Or chart one player<PlayerSearch placeholder="Type a player's name" label="Chart one player" onPick={onPlayer} /></div>
      </section>
    </>
  );
}

function ReadyTop() {
  const spec: TopSpec = { stat: "goals", basis: "season", limit: 7, position: [], league: null, club: null, under_age: null }, res = useApi<TopData>(topUrl(spec));
  if (res.error || (res.data && !res.data.rows?.length)) return null;
  return (
    <ChartCard className="story" title="Who has scored the most this season?" question={res.data ? `${res.data.title}.` : "Drawing…"} actions={<Link className="btn-sm primary" to={`/studio?${topQuery(spec)}`} aria-label="Open: Who has scored the most this season?">Open and change it</Link>}>
      {res.data ? topBars(res.data, {}) : <Skeleton height={300} />}
    </ChartCard>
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
  return { cols: ["player", "squad", ...d.stats, ...pct.map((s) => `${s}_percentile`)], headers: Object.fromEntries(pct.map((s) => [`${s}_percentile`, `${short(s)}, out of 100`])),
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
