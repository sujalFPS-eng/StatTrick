import { useEffect, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { enc, url, useApi, useDebounced, type Gap, type GapMetric, type Gaps as G, type Meta } from "../lib/api";
import { cell, short, UNITS } from "../lib/format";
import { useUrlState } from "../lib/urlState";
import { HeadlineBars, HeatGrid, PitchMap, RangeDots } from "../components/charts";
import DataTable from "../components/DataTable";
import Sections from "../components/Sections";
import PageHeader, { SiblingTabs } from "../components/PageHeader";
import { lastClub, nOf, NOUN, PlayerTile, PlotCard, plural, sOf, rememberClub, STATS, useDates } from "../components/pages/bits";
import { Busy, EmptyState, ErrorBox, Skeleton } from "../components/Status";

const KEYS = ["GK", "DEF", "MID", "ATT"] as const, WHO = { GK: "goalkeepers", DEF: "defenders", MID: "midfielders", ATT: "attackers" };
/** The target in real numbers: the average club plus the wanted share of the spread between clubs. */
const targetOf = (m: GapMetric) => (Math.abs(m.club_z) < 0.05 ? null : m.peer_mean + (m.target_z * (m.club_value - m.peer_mean)) / m.club_z);
/** The three styles in src/system_fit.py, as a fan would say them. */
const STYLE: Record<string, string> = {
  "Positional Dominance & High Tilt": "Their style: keep the ball and play in the other half.",
  "Vertical Transition & Direct Counter": "Their style: win the ball and attack fast.",
  "Compact Low-Block & Resiliency": "Their style: defend deep and stay compact.",
  "Balanced Mid-Block & Pragmatic": "Their style: balanced, a bit of everything.",
};
const idOf = (g: Gap) => `${g.pos_group}-${g.metric.replace("_per90", "")}`;
const f2 = (v: number) => v.toFixed(2);

export default function Gaps() {
  const [sp, setSp] = useSearchParams(), dates = useDates();
  const club = sp.get("club") || lastClub(), unit = sp.get("unit") ?? "";
  const meta = useApi<Meta>(url("/meta"));
  const { v: { age, below: onlyBand }, set, path: here } = useUrlState({ age: 28, below: false }), oldest = useDebounced(age);
  const hash = useLocation().hash.slice(1), [picked, setPicked] = useState("");         // one gap at a time; a shared link opens its own
  const go = (c: string, u: string, tab = "") => setSp((q) => { if (tab) q.set("tab", tab); q.set("club", c); if (u) q.set("unit", u); else q.delete("unit"); return q; }, { replace: true });
  const base = useApi<G>(url(`/clubs/${enc(club)}/gaps`));                                     // the whole club, for the pitch and grid
  const res = useApi<G>(url(`/clubs/${enc(club)}/gaps`, { unit: unit || null, max_age: oldest, only_below_band: onlyBand }));
  useEffect(() => { if (base.data?.club === club && base.data.metrics.length) rememberClub(club); }, [club, base.data]);

  const b = base.data?.club === club ? base.data : null, d = res.data?.club === club ? res.data : null, path = here.includes("club=") ? here : `/gaps?club=${enc(club)}`, thin = b?.status === "thin" || !!b?.thin;
  useEffect(() => { const c = base.data?.club; if (c && !base.loading && c !== club) go(c, unit); }, [base.data, base.loading]);       // eslint-disable-line react-hooks/exhaustive-deps -- "hull city" becomes "Hull City"
  const recent = b?.basis_note ?? "Each player's recent seasons, including other clubs.";
  const clubs = meta.data ? Array.from(new Set([...meta.data.profiled_clubs, ...meta.data.clubs])).sort((x, y) => x.localeCompare(y)) : [club];
  const metricOf = (g: { pos_group: string; metric: string }) => b?.metrics.find((m) => m.pos_group === g.pos_group && m.metric === g.metric);
  const against = (g: Gap) => { const m = metricOf(g), t = m && targetOf(m); return m && m.target_z > 0.05 && t !== null && t !== undefined ? `${f2(g.club_value)} per player each match, against a target of ${f2(t)}` : `${f2(g.club_value)} per player each match, against ${f2(g.peer_mean)} at the average club`; };
  // the API lists every shortfall; the zones and grid call anything this close "on target", so the cards must too
  const real = (gs: Gap[] = []) => gs.filter((g) => g.gap >= 0.25), shownGaps = real(d?.gaps), shownGap = shownGaps.find((g) => idOf(g) === (picked || hash)) ?? shownGaps[0], top = real(b?.gaps)[0];
  const zones = KEYS.map((k) => { const ms = b?.metrics.filter((m) => m.pos_group === k) ?? [], worst = [...ms].sort((x, y) => y.gap - x.gap)[0]; return { key: k, label: UNITS[k], score: ms.length ? -ms.reduce((t, m) => t + m.gap, 0) / ms.length : null, detail: worst && (worst.gap > 0.25 ? `Weakest on ${NOUN[worst.metric]}` : "No clear weakness") }; });
  const have = KEYS.filter((k) => b?.metrics.some((m) => m.pos_group === k)), cols = [...new Set(b?.metrics.map((m) => m.metric))];
  const most = (c: string) => Math.max(...b!.metrics.filter((m) => m.metric === c).map((m) => Math.abs(m.gap))), loud = [...cols].sort((x, y) => most(y) - most(x)).slice(0, 7);      // a video has room for seven
  const weak = [...zones].filter((z) => z.score !== null).sort((x, y) => x.score! - y.score!)[0];

  return (
    <>
      <SiblingTabs group="clubs" club={club} />
      <PageHeader title={club} eyebrow="What a club needs: where the squad falls short, and who could help" tone="orange" motif="box"
        finding={base.error ? undefined : !b ? null : thin ? `We only have ${plural(b.players ?? 0, `${club} player`)}, too few to say what the squad lacks.` : b.status === "no_profile" ? "Too few players with enough minutes to judge this squad." : top ? `Biggest gap: ${UNITS[top.pos_group].toLowerCase()}, ${NOUN[top.metric]}. ${against(top).replace(/^./, (c) => c.toUpperCase())}.` : "Meets its target everywhere we can measure."}
        actions={<label className="field">Club<select value={club} onChange={(e) => go(e.target.value, "")}>{clubs.map((c) => <option key={c}>{c}</option>)}</select></label>} />
      {base.error && <ErrorBox error={base.error} retry={base.retry} />}
      {!b && !base.error && <Skeleton height={420} what={`Analysing ${club}`} />}
      {thin && <EmptyState action={<div className="chips" style={{ justifyContent: "center" }}><Link className="btn" to={`/team/${enc(club)}`}>See the players we have</Link><button type="button" className="btn ghost" onClick={() => go("Arsenal", "")}>See Arsenal instead</button></div>}>We need at least 11 players who have played this season to judge a squad.</EmptyState>}
      {!thin && b?.status === "no_profile" && <EmptyState action={<button type="button" className="btn" onClick={() => go("Arsenal", "")}>See Arsenal instead</button>}>We need at least two players with 400 minutes in the last six seasons in a part of the team to judge it, and {club} doesn't have that yet.</EmptyState>}

      {b && b.metrics.length > 0 && <Sections label={`What ${club} need`} of={[
        { key: "where", name: "Where they are short", ids: ["units", "grid"], body: <div className="grid wide even">
          <PlotCard id="units" note={recent} title="Where the squad is short" question={weak && weak.score! <= -0.25 ? `${weak.label} is furthest below target. Pick a zone to see who could help.` : "No part of the team is short overall. Pick a zone to see its details."} words={["target"]} hook={top ? `Where are ${club} short? Start with ${UNITS[top.pos_group].toLowerCase()}` : `${club} have no clear gap in the squad`} from={STATS} asOf={dates.career} path={path}
            draw={(p) => <PitchMap mode="units" zones={zones} selected={unit || null} onPick={(k) => go(club, k, "help")} {...p} />} />
          <PlotCard id="grid" title="Stat by stat" question="Orange means the club does too little of it for the way they play. Blue means more than enough." words={["target", ...cols]} hook={`${club}, line by line: where they are strong and where they fall short`} from={STATS} asOf={dates.career} path={path}
            note={<>{recent} A side that keeps the ball defends less, so read missing tackles and clearances next to how they play.</>}
            draw={(p) => <HeatGrid scale="diverging" rows={have.map((k) => ({ key: k, label: UNITS[k], short: k }))} cols={(p.width ? loud : cols).map((m) => ({ key: m, label: short(m) }))} selected={unit || null} onPick={(r) => go(club, r, "help")} missing="Not part of their job"
              value={(r, c) => { const m = metricOf({ pos_group: r, metric: c }); return m ? -m.gap : null; }}
              tipLine={(r, c) => { const m = metricOf({ pos_group: r, metric: c })!, t = targetOf(m); return [{ label: "per player each match", value: f2(m.club_value) }, { label: "average club", value: f2(m.peer_mean) }, ...(m.target_z > 0.05 && t !== null ? [{ label: "target", value: f2(t) }] : [])]; }} {...p} />} />
        </div> },
        { key: "help", name: "Who could help", ids: shownGaps.map(idOf), body: <>
        <section className="card">
          <div className="filters">
            <div className="seg small-seg" style={{ gridColumn: "1 / -1", justifySelf: "start" }} role="group" aria-label="Unit">{["", ...KEYS].map((k) => <button key={k} type="button" className={unit === k ? "on" : ""} aria-pressed={unit === k} onClick={() => go(club, k)}>{k ? UNITS[k] : "Whole team"}</button>)}</div>
            <label className="field">Oldest signing: {age}<input type="range" min={18} max={34} value={age} onChange={(e) => set({ age: +e.target.value })} /></label>
            <label className="check"><input type="checkbox" checked={onlyBand} onChange={(e) => set({ below: e.target.checked })} />Only players cheaper than we'd call fair</label>
          </div>
        </section>
      {res.error && !base.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!d && !res.error && <Skeleton shape="cards" />}
      {d && <Busy on={res.loading}>
        {!shownGaps.length && <EmptyState action={unit ? <button type="button" className="btn" onClick={() => go(club, "")}>Show the whole team</button> : undefined}>{d.status === "no_profile" ? `Not enough minutes to judge ${club}'s ${UNITS[unit]?.toLowerCase() ?? "squad"}.` : `${club} ${unit ? `meet their target everywhere in ${UNITS[unit].toLowerCase()}` : "meet their target everywhere"}.`}</EmptyState>}
        {shownGap && <div className={shownGaps.length > 1 ? "gap-list" : "stack"}>
        {shownGaps.length > 1 && <nav className="card gap-nav" aria-label="Gaps, biggest first"><h2>{plural(shownGaps.length, "gap")}, biggest first</h2>{shownGaps.map((g) => <button key={idOf(g)} type="button" className={`pick-row${g === shownGap ? " on" : ""}`} aria-pressed={g === shownGap} onClick={() => setPicked(idOf(g))}><span><strong>{UNITS[g.pos_group]}: {NOUN[g.metric]}</strong><small>{plural(g.candidates.length, "player")} who could help</small></span></button>)}</nav>}
        {[shownGap].map((g) => {
          const m = metricOf(g), t = m ? targetOf(m) : null, group = g.pos_group as keyof typeof WHO, noun = NOUN[g.metric], who = `The ${WHO[group]} ${club} have now`, best = g.candidates.filter((r) => nOf(r, g.metric) !== null);
          const styled = !!m && m.target_z > 0.05 && t !== null;
          return (
            <PlotCard key={`${g.pos_group}-${g.metric}`} id={idOf(g)} title={`${UNITS[group]}: ${noun}`} note={recent} noShare={best.length < 2} from={STATS} asOf={dates.career} path={path}
              words={[g.metric, "target"]} hook={`Who could bring ${club} more ${noun}? ${who} average ${f2(g.club_value)} a match`}
              table={g.candidates.length ? <DataTable rows={g.candidates} cols={["player", "squad", "pos_clean", "age_clean", g.metric, "actual_value_m", "predicted_value_m", "edge_z", "surplus_pct"]} phoneCols={["player", g.metric, "actual_value_m", "predicted_value_m"]} signed={["surplus_pct", "edge_z"]} caption={`Signings for ${noun}`} /> : undefined}
              draw={(p) => {
                // the video shows who could fix it; a single line in a tall frame says little
                if (p.width) {
                  const now = `${club} now`, rows = [...best.slice(0, 6).map((r) => ({ name: sOf(r, "player"), sub: sOf(r, "squad"), value: nOf(r, g.metric)! })), { name: now, sub: `average of their ${WHO[group]}`, value: g.club_value }, { name: "Average club", sub: "", value: g.peer_mean }].sort((x, y) => y.value - x.value);
                  return <HeadlineBars rows={rows} valueLabel={`${noun} per full match`} format={f2} highlight={rows.map((r) => r.name).filter((n) => n !== now && n !== "Average club")} {...p} />;
                }
                const dots = m && <RangeDots club={club} clubZ={m.club_z} targetZ={m.target_z} clubValue={m.club_value} average={m.peer_mean} />;
                return (
                  <div className="stack" style={{ gap: 18 }}>
                    <div className="gap-top">
                      <p className="gap-say">{who} average <b>{f2(g.club_value)}</b> {noun} per full match. The average club gets {f2(g.peer_mean)}{styled ? `, and the way ${club} play needs ${f2(t!)}` : ""}.{g.archetype && <span className="small muted" style={{ display: "block", marginTop: 6, fontFamily: "Inter, sans-serif", fontWeight: 400 }}>{STYLE[g.archetype] ?? `Style: ${g.archetype}`}</span>}</p>
                      {dots}
                    </div>
                    {g.candidates.length ? <><h3>Who could fix it</h3><div className="p-tiles">{g.candidates.map((r) => <PlayerTile key={String(r.player)} r={r} stat={{ value: cell(g.metric, r[g.metric]), label: `${noun}${nOf(r, "fit") !== null ? `, club fit ${Math.round(nOf(r, "fit")!)}` : ""}` }} />)}</div></>
                      : <p className="muted">Nobody with these filters is both good at this and cheaper than our estimate. Raise the age{onlyBand ? " or include players with a fair price" : ""}.</p>}
                  </div>);
              }} />
          );
        })}
        </div>}
      </Busy>}
        </> },
      ]} />}
    </>
  );
}
