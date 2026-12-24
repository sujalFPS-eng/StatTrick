import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { enc, url, useApi, useDebounced, type Compare, type Meta, type PlayerDetail, type Replace as R, type SearchHit } from "../lib/api";
import { live } from "../lib/flags";
import { eur, posName, posPlural } from "../lib/format";
import { useShortlist } from "../lib/shortlist";
import { useUrlState } from "../lib/urlState";
import { Butterfly, eurTick, LabelledScatter, surname } from "../components/charts";
import PlayerSearch from "../components/PlayerSearch";
import DataTable, { downloadCsv } from "../components/DataTable";
import PageHeader, { SiblingTabs } from "../components/PageHeader";
import { ageOf, clubOf, ENOUGH, flyRows, nOf, PlotCard, plural, PRICES, READ, SaveButton, score, settled, sOf, STATS, tall, useDates } from "../components/pages/bits";
import { Busy, EmptyState, ErrorBox, Skeleton } from "../components/Status";

const COLS = live(["player", "squad", "pos_clean", "age_clean", "similarity", "fit", "actual_value_m", "predicted_value_m", "edge_z", "forecast_change_pct", "contract_years_left"]);
/** budget 0 = let the API suggest one; vs = the candidate shown face to face. */
const START = { club: "", budget: 0, age: 28, same: true, rank: "blend", vs: "" };
const RANKS = [["blend", "Best overall"], ["similarity", "Most alike"], ["edge", "Best value"], ["fit", "Best club fit"]];

export default function Replace() {
  const [sp, setSp] = useSearchParams(), nav = useNavigate(), dates = useDates(), sl = useShortlist();
  const player = sp.get("player") ?? "";
  const meta = useApi<Meta>(url("/meta")), target = useApi<PlayerDetail>(player ? url(`/players/${enc(player)}`) : null);
  const { v: f, set, path } = useUrlState(START), { club, age } = f, rank = RANKS.some(([r]) => r === f.rank) ? f.rank : "blend";
  const [more, setMore] = useState(false);
  const pick = (p: string) => setSp({ player: p });
  const q = useDebounced(player ? url("/replace", { player, club: club || null, max_value: f.budget || null, max_age: age, same_position: f.same, rank_by: rank }) : null);
  const res = useApi<R>(q), d = player ? res.data : null, rows = d?.rows ?? [], t = target.data?.profile.player === player ? target.data.profile : null;
  const chosen = rows.find((r) => r.player === f.vs) ?? rows[0], name = chosen && sOf(chosen, "player");
  const max = f.budget || d?.max_value || 20, best = rows[0], fresh = q?.includes(`player=${enc(player).replace(/%20/g, "+")}`) ?? false;

  if (!player) return (
    <>
      <PageHeader title="Replace a player" motif="swap" finding="Pick a player who is leaving. We find others who play the same way, within your budget." actions={<PlayerSearch placeholder="Who is leaving?" label="Player to replace" onPick={pick} />} />
      <SiblingTabs group="scouting" />
      <Start saved={sl.list} onPick={pick} />
    </>
  );
  const alike = [...rows].sort((a, b) => nOf(b, "similarity")! - nOf(a, "similarity")!), lead = settled(rows)[0], cheaper = t?.actual_value_m != null && lead ? t.actual_value_m - (nOf(lead, "actual_value_m") ?? 0) : 0;
  return (
    <>
      <PageHeader title={`Replace ${player}`} motif="swap" eyebrow={t ? `${t.squad} · ${posName(t.pos_clean)}, ${ageOf(t.age_clean)} · ${eur(t.actual_value_m)}` : undefined}
        finding={res.error ? undefined : !d || !fresh ? null : !best ? (d.thin ? `We have too few detailed stats for ${player} to find a good match.` : "Nobody fits these limits.") : `${sOf(best, "player")} is ${rank === "similarity" || alike[0] === best ? "the closest match" : "the best option"} under ${eur(max)}: ${Math.round(nOf(best, "similarity")!)}% alike, ${eur(best.actual_value_m)}${best.priced_at ? `, a price from their time at ${best.priced_at}` : ""}.`}
        actions={<PlayerSearch placeholder="Someone else" label="Player to replace" onPick={pick} />} />
      <SiblingTabs group="scouting" player={player} />
      <section className="card">
        <div className="filters">
          <label className="field">Buying club<select value={club || d?.club || ""} onChange={(e) => set({ club: e.target.value })}>{[...new Set([...(d ? [d.club] : []), ...(meta.data?.profiled_clubs ?? [])])].map((c) => <option key={c}>{c}</option>)}</select></label>
          <label className="field">Budget: {eur(max)}<input type="range" min={1} max={200} value={max} onChange={(e) => set({ budget: +e.target.value })} /></label>
          <label className="field">Rank by<select value={rank} onChange={(e) => set({ rank: e.target.value })}>{RANKS.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></label>
          <button type="button" className="btn ghost" aria-expanded={more} onClick={() => setMore(!more)}>{more ? "Fewer filters" : "More filters"}</button>
        </div>
        {more && <div className="filters">
          <label className="field">Oldest: {age}<input type="range" min={17} max={36} value={age} onChange={(e) => set({ age: +e.target.value })} /></label>
          <label className="check"><input type="checkbox" checked={f.same} onChange={(e) => set({ same: e.target.checked })} />Same position only</label>
        </div>}
      </section>
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!d && !res.error && <Skeleton height={440} what="Finding replacements" />}
      {d && !best && d.thin && <EmptyState>Style matching needs enough minutes with detailed stats, and {player} doesn't have them yet. Pick someone else above.</EmptyState>}
      {d && !best && !d.thin && <EmptyState action={<button type="button" className="btn" onClick={() => { set({ age: 36, same: false, budget: 200 }); }}>Widen the search</button>}>Nobody fits. Raise the budget or age, or look beyond the same position.</EmptyState>}
      {d && best && chosen && (
        <Busy on={res.loading}>
          <div className="grid wide even">
            <PlotCard id="options" title="Who plays the same way, and what do they cost?" question="Higher means a more similar style, further left means cheaper. Pick a dot to compare." words={["similarity", "actual_value_m"]} from={PRICES} asOf={dates.values} path={path}
              hook={!lead ? `Who plays like ${player}?` : `${sOf(lead, "player")} plays ${Math.round(nOf(lead, "similarity")!)}% like ${player}${cheaper > 0 ? `, for ${eur(cheaper)} less` : ""}`}
              note={`The style scale doesn't start at 0. Bigger dots suit ${d.club} better${rows.some((r) => nOf(r, "fit") === null) ? "; hollow ones can't be judged" : ""}.`}
              draw={(p) => <LabelledScatter points={rows.map((r) => { const f = nOf(r, "fit"); return { name: sOf(r, "player"), sub: `${clubOf(r)}, ${ageOf(r.age_clean)}`, x: nOf(r, "actual_value_m") ?? 0, y: nOf(r, "similarity")!, r: f === null ? 7 : f >= 80 ? 10 : f >= 60 ? 8 : 6, hollow: f === null, note: f === null ? "club fit not known" : `club fit ${Math.round(f)}` }; })}
                labels={[...(p.width && lead ? [sOf(lead, "player")] : []), name!, ...rows.slice(0, 5).map((r) => sOf(r, "player")).filter((n) => n !== name)]} selected={p.width ? null : name} vline={t?.actual_value_m ? { x: t.actual_value_m, label: `${surname(player)} ${eur(t.actual_value_m)}` } : undefined}
                zero={{ y: false }} xMax={Math.min(max, 1.3 * Math.max(t?.actual_value_m ?? 0, ...rows.map((r) => nOf(r, "actual_value_m") ?? 0)))} xLabel="Market price" yLabel="Style match, %" xFormat={eurTick} onPick={(n) => set({ vs: n })} {...p} {...tall(p, 520)} />} />
            <Versus a={player} b={name!} career={dates.career} actions={<><SaveButton player={name!} /><button type="button" className="btn-sm" onClick={() => nav(`/compare?player=${enc(player)}&player=${enc(name!)}`)}>Full comparison</button></>} />
          </div>
          <section className="card">
            <div className="chart-head"><h2>All {rows.length} options</h2><div className="chart-actions"><button type="button" className="btn-sm" onClick={() => downloadCsv(rows, COLS, "stattrick_replace.csv")}>Download CSV</button><button type="button" className="btn-sm primary" onClick={() => sl.add(rows.slice(0, 5).map((r) => sOf(r, "player")))}>☆ Shortlist the top {Math.min(5, rows.length)}</button></div></div>
            <DataTable rows={rows} cols={COLS} hidden={["contract_years_left"]} phoneCols={["player", "similarity", "actual_value_m", "predicted_value_m"]} signed={["edge_z", "forecast_change_pct"]} bars={{ similarity: 100, fit: 100, edge_z: 4 }} caption="Replacement candidates" />
            <div className="small muted">Only players who have played this season, within the budget and age, and not already at {d.club}. A style match doesn't say who is better. "Best overall" is half style, a quarter price, a quarter club fit, so a cheap player with the right style can lead it without being as good. A blank club fit means a goalkeeper, or too few players at the club to judge.</div>
          </section>
        </Busy>
      )}
    </>
  );
}

function Versus({ a, b, career, actions }: { a: string; b: string; career?: string; actions: React.ReactNode }) {
  const res = useApi<Compare>(url("/compare", { player: [a, b] })), d = res.data;
  if (res.error) return <ErrorBox error={res.error} retry={res.retry} />;
  if (!d) return <section className="card"><Skeleton height={420} /></section>;
  const [x, y] = d.players.map((p) => sOf(p, "player")), rows = flyRows(d, x, y ?? x), s = score(rows), basis = posPlural(d.basis_position);
  return <PlotCard id="versus" noShare={s.of < ENOUGH} title={`${surname(x)} v ${surname(y ?? x)}`} question={s.of < ENOUGH ? `Only ${plural(s.of, "stat")} recorded for both: too few to say who is better.` : s.right ? `${surname(y)} is ahead on ${s.right} of ${s.of} stats.` : `${surname(x)} is ahead on every stat recorded for both.`} busy={res.loading} actions={actions} read={`The longer bar wins the row. ${READ}`} words={rows.flatMap((r) => r.key ?? [])} from={`${STATS}, per full match`} asOf={career} path={`/compare?player=${enc(x)}&player=${enc(y ?? x)}#stats`}
    hook={`Can ${y} replace ${x}?`} draw={(p) => <Butterfly left={x} right={y ?? x} rows={rows} basis={basis} {...p} />} />;
}

/** Nobody chosen: well-known names and your own shortlist, one tap each. */
function Start({ saved, onPick }: { saved: string[]; onPick: (p: string) => void }) {
  const res = useApi<SearchHit[]>(url("/players", { limit: 6, active_only: true }));
  if (res.error) return <ErrorBox error={res.error} retry={res.retry} />;
  if (!res.data) return <Skeleton shape="cards" />;
  return (
    <>
      <h2>Start with one of these</h2>
      <div className="start-cards">{res.data.map((h) => <button key={h.player} type="button" className="start-card" onClick={() => onPick(h.player)}><span className="small muted">{h.squad}</span><strong>{h.player}</strong><span className="muted">{posName(h.pos_clean)}, {ageOf(h.age_clean)} · {eur(h.actual_value_m)}</span></button>)}</div>
      {saved.length > 0 && <div className="chips"><span className="muted" style={{ alignSelf: "center" }}>From your shortlist:</span>{saved.slice(0, 12).map((p) => <button key={p} type="button" className="chip removable" onClick={() => onPick(p)}>{p}</button>)}</div>}
    </>
  );
}
