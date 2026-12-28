import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { enc, url, useApi, type Clone, type Compare as C, type PlayerDetail, type Row, type StudioData } from "../lib/api";
import { live } from "../lib/flags";
import { cell, eur, HINTS, label, posName, posPlural, short } from "../lib/format";
import { statName } from "../lib/glossary";
import { useUrlState } from "../lib/urlState";
import PlayerSearch from "../components/PlayerSearch";
import { Butterfly, Dumbbell, eurTick, HeatGrid, numTick, Pizza, Radar, SERIES, STAT_GROUP, surname, ValueLines, type ChartProps } from "../components/charts";
import { useCut } from "../components/DataTable";
import Words from "../components/Words";
import Sections from "../components/Sections";
import PageHeader, { SiblingTabs } from "../components/PageHeader";
import { ageOf, clubOf, ENOUGH, flyRows, nOf, pizzaSlices, PlotCard, plural, PRICES, READ, SaveButton, score, sOf, STATS, useDates } from "../components/pages/bits";
import { Busy, ErrorBox, Skeleton } from "../components/Status";

const FACTS = live(["age_clean", "min", "contract_years_left", "actual_value_m", "predicted_value_m", "forecast_value_m"]);
const SEASON_STATS = ["gls_per90", "ast_per90", "xg_per90", "xag_per90", "sh_per90"], KEEPER_STATS = ["saves_per90", "psxg_net_per90"];
/** The rows of a 3 or 4 player video grid: all 13 would be too small to read. */
const VIDEO = ["gls_per90", "xg_per90", "ast_per90", "xag_per90", "pass_per90", "drb_per90", "tkl_per90", "int_per90"];
const EXAMPLES = [["Bukayo Saka", "Lamine Yamal"], ["Erling Haaland", "Kylian Mbappé"], ["Declan Rice", "Pedri"]];
const link = (ps: string[]) => `/compare?${ps.map((p) => `player=${enc(p)}`).join("&")}`;

export default function Compare() {
  const [sp, setSp] = useSearchParams(), nav = useNavigate(), dates = useDates();
  const players = [...new Set(sp.getAll("player"))].slice(0, 4), many = players.length > 1;
  const res = useApi<C>(players.length ? url("/compare", { player: players }) : null);
  const d = res.data && players.length ? res.data : null, names = d?.players.map((p) => sOf(p, "player")) ?? [];
  const setPlayers = (ps: string[]) => { const n = new URLSearchParams(); ps.forEach((p) => n.append("player", p)); for (const k of ["stat", "view", "tab"]) if (sp.has(k)) n.set(k, sp.get(k)!); setSp(n); };
  const add = (p: string) => !players.includes(p) && setPlayers([...players, p]);

  const rows = names.length === 2 ? flyRows(d!, names[0], names[1]) : [], sc = score(rows);
  const basis = posPlural(d?.basis_position), mixed = [...new Set(d?.players.map((p) => p.pos_clean))].length > 1;
  const keepers = d?.players.filter((p) => p.pos_clean === "GK").length ?? 0, alike = d?.comparable ?? !(keepers && keepers < names.length);
  const finding = !players.length ? "Pick two to four players and see who is better at what." : !d || d.players.length !== players.length || res.loading ? (res.error ? undefined : null)
    : names.length === 1 ? `Add someone to put beside ${surname(names[0])}.`
    : !alike ? "Different jobs, so no overall winner."
    : names.length === 2 && sc.of < ENOUGH ? `Only ${plural(sc.of, "stat")} recorded for both: too few to say who is better.`
    : names.length === 2 ? (sc.left === sc.right ? `Level: each is ahead on ${sc.left} of ${sc.of} stats.` : `${sc.left > sc.right ? names[0] : names[1]} is ahead on ${Math.max(sc.left, sc.right)} of ${sc.of} stats.`)
    : leaderLine(d);

  return (
    <>
      <SiblingTabs group="scouting" player={players[0]} />
      <PageHeader title="Compare players" eyebrow="Two to four players, stat by stat" tone="split" motif="halfway" finding={finding}
        actions={players.length < 4 && <PlayerSearch placeholder={many ? "Add another player" : "Add a player"} label="Add a player to compare" onPick={add} />}>
        {d && <ul className="versus">{d.players.map((p, i) => (
          <li key={names[i]} style={{ borderColor: SERIES[i] }}>
            <button type="button" className="icon-btn" aria-label={`Remove ${names[i]}`} onClick={() => setPlayers(players.filter((_, k) => k !== i))}>✕</button>
            <h2 className={names.length > 2 ? "tight" : ""}><Link to={`/player/${enc(names[i])}`}>{names[i]}</Link></h2>
            <div className="muted">{sOf(p, "squad")} · {posName(p.pos_clean)}, {ageOf(p.age_clean)}</div>
            <div className="vs-price">{p.actual_value_m != null && <b>{eur(p.actual_value_m)}</b>} <span className="muted">{p.actual_value_m != null ? "market price" : "No market price yet"}{p.priced_at && `, from their time at ${p.priced_at}`}</span></div>
          </li>
        ))}</ul>}
        {!players.length && <div className="chips">{EXAMPLES.map((e) => <Link key={e[0]} className="btn ghost" to={link(e)}>{e.map(surname).join(" v ")}</Link>)}</div>}
      </PageHeader>

      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!d && res.loading && <Skeleton height={460} />}
      {!players.length && <Example career={dates.career} />}
      {d && names.length === 1 && <Single name={names[0]} onAdd={add} />}
      {d && names.length > 1 && (
        <Busy on={res.loading}>
          <Sections label="Comparison" of={[
            { key: "stats", name: "Who is better", ids: ["stats"], body: alike ? <Main d={d} names={names} mixed={mixed} basis={basis} career={dates.career} thin={names.length === 2 && sc.of < ENOUGH} />
            : <section className="card"><h2>A goalkeeper and an outfield player</h2><p className="muted" style={{ margin: 0 }}>Their stats measure different work, so we don't rank one against the other. Prices still compare.</p>
              <div className="chips">{names.map((n) => <Link key={n} className="btn-sm" to={link([n])}>Compare {surname(n)} with similar players</Link>)}</div></section> },
            { key: "price", name: "Price", ids: ["history", "prices"], body: <div className="grid wide even">
            <ValueOverTime names={names} asOf={dates.values} />
            <PlotCard id="prices" title="Market price and our estimate" question="Is either of them overpriced? The pale bar shows the prices we'd call fair." words={["actual_value_m", "predicted_value_m", "pred_value_low_m"]} from={PRICES} asOf={dates.values} path={link(names)}
              hook={priceHook(d)} draw={(p) => <Dumbbell rows={d.players.filter((r) => nOf(r, "actual_value_m") !== null && nOf(r, "predicted_value_m") !== null).map((r) => ({ name: sOf(r, "player"), sub: clubOf(r, p), a: nOf(r, "actual_value_m")!, b: nOf(r, "predicted_value_m")!, low: nOf(r, "pred_value_low_m"), high: nOf(r, "pred_value_high_m") }))} aLabel="Market price" bLabel="Our estimate" onPick={(n) => nav(`/player/${enc(n)}`)} {...p} />} />
          </div> },
            alike && { key: "seasons", name: "Season by season", ids: ["seasons"], body: <Seasons key={String(keepers > 0)} names={names} asOf={dates.stats} choices={keepers ? KEEPER_STATS : SEASON_STATS} /> },
            { key: "numbers", name: "All the numbers", body: <SideBySide d={d} names={names} alike={alike} /> },
          ]} />
          <div className="chips">{names.map((n) => <span key={n} className="chip-row"><strong>{surname(n)}</strong><SaveButton player={n} /></span>)}</div>
        </Busy>
      )}
    </>
  );
}

/** Nobody picked: show what the page does with a real pair. */
function Example({ career }: { career?: string }) {
  const [a, b] = EXAMPLES[0], d = useApi<C>(url("/compare", { player: [a, b] })).data;
  return d ? <Main d={d} names={[a, b]} mixed={false} basis={posPlural(d.basis_position)} career={career} title={`For example: ${surname(a)} v ${surname(b)}`} /> : null;
}

const leads = (d: C) => {
  const names = d.players.map((p) => sOf(p, "player")), stats = Object.keys(STAT_GROUP).filter((s) => names.every((n) => d.percentiles_all[n]?.[s] != null));
  const best = (s: string) => { const vs = names.map((n) => d.percentiles_all[n][s]!), m = Math.max(...vs); return vs.filter((v) => v === m).length === 1 ? vs.indexOf(m) : -1; };
  return { names, of: stats.length, counts: names.map((_, i) => stats.filter((s) => best(s) === i).length) };
};
function leaderLine(d: C) {
  const { names, of, counts } = leads(d), m = Math.max(...counts), top = names.filter((_, i) => counts[i] === m);
  return top.length > 1 ? `${top.map(surname).join(" and ")} each lead on ${m} of ${of} stats.` : `${top[0]} leads on ${m} of ${of} stats, more than anyone else here.`;
}
function priceHook(d: C) {
  const [a, b] = [...d.players].sort((x, y) => (nOf(y, "actual_value_m") ?? 0) - (nOf(x, "actual_value_m") ?? 0));
  const at = (r: Row) => `${eur(r.actual_value_m)}${r.priced_at ? ` (priced at ${r.priced_at})` : ""}`;
  return `${sOf(a, "player")} costs ${at(a)}, ${sOf(b, "player")} ${at(b)}. Our estimates: ${eur(a.predicted_value_m)} and ${eur(b.predicted_value_m)}`;
}

/** Two players: bars face to face. Three or four: a coloured grid. The radar stays as another view. */
function Main({ d, names, mixed, basis, career, title = "Who is better at what", thin }: { d: C; names: string[]; mixed: boolean; basis: string; career?: string; title?: string; thin?: boolean }) {
  const { v, set } = useUrlState({ view: "" }), radar = v.view === "radar", setRadar = (on: boolean) => set({ view: on ? "radar" : "" }), two = names.length === 2, rows = two ? flyRows(d, names[0], names[1]) : [];
  const cols = Object.keys(STAT_GROUP).filter((s) => names.some((n) => d.percentiles_all[n]?.[s] != null)).map((s) => ({ key: s, label: short(s) }));
  const few = cols.filter((c) => VIDEO.includes(c.key));
  const gaps = [...rows].filter((r) => r.l !== null && r.r !== null).sort((a, b) => Math.abs(b.l! - b.r!) - Math.abs(a.l! - a.r!)), g = gaps[0];
  const draw = (p: ChartProps) => radar ? <Radar axes={d.radar.stats.map(short)} series={names.map((name) => ({ name, values: d.radar.percentiles[name] ?? [] }))} {...p} />
    : two ? <Butterfly left={names[0]} right={names[1]} rows={rows} basis={basis} {...p} />
    : <HeatGrid scale="sequential" missing="Not recorded" rows={names.map((n) => ({ key: n, label: n, short: surname(n) }))} cols={p.width ? few : cols} value={(r, c) => d.percentiles_all[r]?.[c] ?? null} basis={`${basis}${mixed ? `, ${surname(names[0])}'s position` : ""}${p.width && few.length < cols.length ? `. ${few.length} of ${cols.length} stats shown` : ""}`} {...p} />;
  return (
    <PlotCard id="stats" title={title} noShare={thin} words={cols.map((c) => c.key)} read={`${two && !radar ? "The longer bar wins the row." : radar ? "The further out a line goes, the better." : "Each row is a player, each column a stat, and a stronger colour is better."} ${READ}`} from={`${STATS}, per full match`} asOf={career} path={`${link(names)}${radar ? "&view=radar" : ""}`} draw={draw}
      question={<>{g ? `Widest gap: ${g.label.toLowerCase()}, where ${surname(g.l! > g.r! ? names[0] : names[1])} is ahead ${Math.round(Math.max(g.l!, g.r!))} to ${Math.round(Math.min(g.l!, g.r!))}. ` : ""}Scores are out of 100, against other {basis}{mixed ? `. That is ${surname(names[0])}'s position, so take care with players from another one` : ""}.</>}
      hook={two ? `${names[0]} or ${names[1]}: who is better at what?` : `${names.slice(0, -1).map(surname).join(", ")} and ${surname(names[names.length - 1])}, stat by stat`}
      note={radar && d.radar.dropped.length > 0 ? `Left off, not recorded for everyone: ${d.radar.dropped.map(short).join(", ")}.` : undefined}
      actions={<div className="seg small-seg"><button type="button" className={radar ? "" : "on"} aria-pressed={!radar} onClick={() => setRadar(false)}>{two ? "Face to face" : "Grid"}</button><button type="button" className={radar ? "on" : ""} aria-pressed={radar} onClick={() => setRadar(true)}>Radar</button></div>} />
  );
}

function ValueOverTime({ names, asOf }: { names: string[]; asOf?: string }) {
  const res = useApi<StudioData>(url("/studio/data", { player: names, chart: "value" })), s = res.data?.series ?? [];
  if (res.error) return <ErrorBox error={res.error} retry={res.retry} />;
  if (!res.data) return <section className="card"><Skeleton height={300} /></section>;
  const peak = s.flatMap((x) => x.points.map((p) => ({ n: x.player, v: p.value ?? 0, d: p.date! }))).sort((a, b) => b.v - a.v)[0];
  return <PlotCard id="history" title="Price over the years" question={peak && `Highest so far: ${surname(peak.n)} at ${eur(peak.v)} in ${peak.d.slice(0, 4)}.`} busy={res.loading} from="FotMob and Transfermarkt, averaged" asOf={asOf} path={link(names)} hook={`${names.map(surname).join(" v ")}: whose price climbed faster?`}
    draw={(p) => <ValueLines series={s.map((x) => ({ name: x.player, points: x.points.map((q) => ({ x: q.date!, y: q.value })) }))} yLabel="Market price" yFormat={eurTick} tipFormat={eur} {...p} />} />;
}

function Seasons({ names, asOf, choices }: { names: string[]; asOf?: string; choices: string[] }) {
  const { v, set } = useUrlState({ stat: "" }), stat = choices.includes(v.stat) ? v.stat : choices[choices.length > 2 ? 2 : 0], res = useApi<StudioData>(url("/studio/data", { player: names, stat: [stat], chart: "line" }));
  if (res.error) return <ErrorBox error={res.error} retry={res.retry} />;
  const s = res.data?.series ?? [], shown = res.data?.stats[0] ?? stat;
  return (
    <PlotCard id="seasons" title="Season by season" words={[shown, "per90"]} question={`${label(shown)}, one point for each league season. A gap in a line means nothing was recorded.`} from={STATS} asOf={asOf} path={`${link(names)}&stat=${stat}`} busy={res.loading} hook={`${names.map(surname).join(" v ")}: ${label(shown)}, season by season`}
      actions={<div className="chips" role="group" aria-label="Stat">{choices.map((x) => <button key={x} type="button" className={`chip toggle ${x === stat ? "on" : ""}`} aria-pressed={x === stat} onClick={() => set({ stat: x })}>{short(x)}</button>)}</div>}
      draw={(p) => res.data ? <ValueLines kind="steps" series={s.map((x) => ({ name: x.player, points: x.points.map((q) => ({ x: q.season!, y: q.value })) }))} yLabel={label(shown)} yFormat={numTick} tipFormat={(v) => v.toFixed(2)} {...p} /> : <Skeleton height={300} />} />
  );
}

/** The raw numbers, with the leader of each row in bold. */
function SideBySide({ d, names, alike }: { d: C; names: string[]; alike: boolean }) {
  const { wrap, cut, measure, className } = useCut(names.length), month = useDates().month;
  const stats = Object.keys(STAT_GROUP).filter((s) => names.some((n) => d.percentiles_all[n]?.[s] != null));
  return (
    <section className="card">
      <div className="chart-head"><div><h2>The numbers</h2><p>{alike ? "▲ marks the best of the row." : "Side by side for reference, not for ranking."}{(cut.l || cut.r) && <b> Swipe sideways to see all {names.length}.</b>}</p></div></div>
      <div className={className}><div className="table-wrap" ref={wrap} onScroll={measure} tabIndex={0} role="region" aria-label="The numbers"><table className="sticky facts">
        <thead><tr><th className="first" scope="col">Stats per full match</th>{names.map((n, i) => <th key={n} className="num" scope="col"><span className="swatch" style={{ background: SERIES[i] }} /> {surname(n)}</th>)}</tr></thead>
        <tbody>{[...stats, ...FACTS].map((f) => {
          const vs = d.players.map((p) => (f in STAT_GROUP && d.percentiles_all[sOf(p, "player")]?.[f] == null ? null : nOf(p, f))), nums = vs.filter((v): v is number => v !== null), top = Math.max(...nums), one = alike && f in STAT_GROUP && nums.length > 1 && nums.filter((v) => v === top).length === 1;
          return <tr key={f}><td className="first" title={HINTS[f]}>{f in STAT_GROUP ? statName(f) : label(f)}{f === "contract_years_left" && <small className="muted"> recorded {month}</small>}</td>{vs.map((v, i) => <td key={names[i]} className="num">{v === null ? <span className="muted">not recorded</span> : one && v === top ? <strong>▲ {cell(f, v)}</strong> : cell(f, v)}</td>)}</tr>;
        })}</tbody>
      </table></div></div>
      <Words title="What each line means" of={["per90", ...stats, "min", "actual_value_m", "predicted_value_m"]} />
    </section>
  );
}

function Single({ name, onAdd }: { name: string; onAdd: (p: string) => void }) {
  const det = useApi<PlayerDetail>(url(`/players/${enc(name)}`)).data, like = useApi<Clone[]>(url(`/players/${enc(name)}/clones`, { top_k: 6, same_position: true })).data;
  if (!det) return <Skeleton height={420} />;
  return (
    <div className="split-7-5">
      <PlotCard id="stats" title={`${surname(name)} so far`} read={`Longer slices are better. ${READ}`} question={`Scores out of 100 against other ${posPlural(det.profile.pos_clean)}.`} from={STATS} hook={`${name} against every other ${posName(det.profile.pos_clean).toLowerCase()}`} path={link([name])} draw={(p) => <Pizza name={name} basis={posPlural(det.profile.pos_clean)} slices={pizzaSlices(det)} {...p} />} />
      <section className="card"><h2>Compare with</h2><p className="muted" style={{ margin: 0 }}>{plural(like?.length ?? 0, "player")} with a similar style in the same position.</p>
        {(like ?? []).map((c) => <button key={c.player} type="button" className="pick-row" onClick={() => onAdd(c.player)}><span><strong>{c.player}</strong><small>{c.squad} · {eur(c.actual_value_m)}</small></span><span className="pos">{c.similarity?.toFixed(0)}% alike</span></button>)}
      </section>
    </div>
  );
}
