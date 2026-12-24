import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { enc, url, useApi, useDebounced, type Gap, type GapMetric, type Gaps as G, type Meta } from "../lib/api";
import { cell, short, UNITS } from "../lib/format";
import { HeatGrid, PitchMap, RangeDots } from "../components/charts";
import DataTable from "../components/DataTable";
import PageHeader, { SiblingTabs } from "../components/PageHeader";
import { lastClub, NOUN, PlayerTile, PlotCard, poss, rememberClub, STATS, useDates } from "../components/pages/bits";
import { Busy, EmptyState, ErrorBox, Skeleton } from "../components/Status";

const KEYS = ["GK", "DEF", "MID", "ATT"] as const, WHO = { GK: "goalkeepers", DEF: "defenders", MID: "midfielders", ATT: "attackers" };
/** The target in real numbers: the average club plus the wanted share of the spread between clubs. */
const targetOf = (m: GapMetric) => (Math.abs(m.club_z) < 0.05 ? null : m.peer_mean + (m.target_z * (m.club_value - m.peer_mean)) / m.club_z);
const f2 = (v: number) => v.toFixed(2);

export default function Gaps() {
  const [sp, setSp] = useSearchParams(), dates = useDates();
  const club = sp.get("club") || lastClub(), unit = sp.get("unit") ?? "";
  const meta = useApi<Meta>(url("/meta"));
  const [age, setAge] = useState(28), [onlyBand, setOnlyBand] = useState(false), oldest = useDebounced(age);
  const go = (c: string, u: string) => setSp({ club: c, ...(u && { unit: u }) }, { replace: true });
  const base = useApi<G>(url(`/clubs/${enc(club)}/gaps`));                                     // the whole club, for the pitch and grid
  const res = useApi<G>(url(`/clubs/${enc(club)}/gaps`, { unit: unit || null, max_age: oldest, only_below_band: onlyBand }));
  useEffect(() => { if (base.data?.club === club && base.data.metrics.length) rememberClub(club); }, [club, base.data]);

  const b = base.data?.club === club ? base.data : null, d = res.data?.club === club ? res.data : null, path = `/gaps?club=${enc(club)}${unit ? `&unit=${unit}` : ""}`;
  const clubs = meta.data ? Array.from(new Set([...meta.data.profiled_clubs, ...meta.data.clubs])).sort((x, y) => x.localeCompare(y)) : [club];
  const metricOf = (g: { pos_group: string; metric: string }) => b?.metrics.find((m) => m.pos_group === g.pos_group && m.metric === g.metric);
  const against = (g: Gap) => { const m = metricOf(g), t = m && targetOf(m); return m && m.target_z > 0.05 && t !== null && t !== undefined ? `${f2(g.club_value)} per 90 against a target of ${f2(t)}` : `${f2(g.club_value)} per 90 against ${f2(g.peer_mean)} at the average club`; };
  const top = b?.gaps[0];
  const zones = KEYS.map((k) => { const ms = b?.metrics.filter((m) => m.pos_group === k) ?? [], worst = [...ms].sort((x, y) => y.gap - x.gap)[0]; return { key: k, label: UNITS[k], score: ms.length ? -ms.reduce((t, m) => t + m.gap, 0) / ms.length : null, detail: worst && (worst.gap > 0.25 ? `Weakest on ${NOUN[worst.metric]}` : "No clear weakness") }; });
  const have = KEYS.filter((k) => b?.metrics.some((m) => m.pos_group === k)), cols = [...new Set(b?.metrics.map((m) => m.metric))];
  const most = (c: string) => Math.max(...b!.metrics.filter((m) => m.metric === c).map((m) => Math.abs(m.gap))), loud = [...cols].sort((x, y) => most(y) - most(x)).slice(0, 7);      // a video has room for seven
  const weak = [...zones].filter((z) => z.score !== null).sort((x, y) => x.score! - y.score!)[0];

  return (
    <>
      <PageHeader title={club} eyebrow="What should this club buy?" tone="orange" motif="box"
        finding={base.error ? undefined : !b ? null : b.status === "no_profile" ? "Too few players with enough minutes to judge this squad." : top ? `Biggest gap: ${UNITS[top.pos_group].toLowerCase()}, ${NOUN[top.metric]}. ${against(top).replace(/^./, (c) => c.toUpperCase())}.` : "Meets its target everywhere we can measure."}
        actions={<label className="field">Club<select value={club} onChange={(e) => go(e.target.value, "")}>{clubs.map((c) => <option key={c}>{c}</option>)}</select></label>} />
      <SiblingTabs group="clubs" club={club} />
      {base.error && <ErrorBox error={base.error} retry={base.retry} />}
      {!b && !base.error && <Skeleton height={420} what={`Analysing ${club}`} />}
      {b?.status === "no_profile" && <EmptyState action={<button type="button" className="btn" onClick={() => go("Arsenal", "")}>See Arsenal instead</button>}>We need at least two players with 400 career minutes in a unit to judge it, and {club} doesn't have that yet.</EmptyState>}

      {b && b.metrics.length > 0 && (
        <div className="grid wide even">
          <PlotCard title="Where the squad is short" question={weak && weak.score! <= -0.25 ? `${weak.label} is furthest below target. Pick a zone to see only its gaps.` : "No unit is short overall. Pick a zone to see its details."} hook={top ? `Where are ${club} short? Start with ${UNITS[top.pos_group].toLowerCase()}` : `${club} have no clear gap in the squad`} from={STATS} asOf={dates.career} path={path}
            draw={(p) => <PitchMap mode="units" zones={zones} selected={unit || null} onPick={(k) => go(club, unit === k ? "" : k)} {...p} />} />
          <PlotCard title="Stat by stat" question="Each unit against the target its own style sets. Orange is short, blue is above." hook={`${club}, unit by unit: where they beat their target and where they don't`} from={STATS} asOf={dates.career} path={path}
            note="A side that keeps the ball defends less, so read missing tackles and clearances next to how they play."
            draw={(p) => <HeatGrid scale="diverging" rows={have.map((k) => ({ key: k, label: UNITS[k], short: k }))} cols={(p.width ? loud : cols).map((m) => ({ key: m, label: short(m) }))} selected={unit || null} onPick={(r) => go(club, unit === r ? "" : r)} missing="Not part of this unit's job"
              value={(r, c) => { const m = metricOf({ pos_group: r, metric: c }); return m ? -m.gap : null; }}
              tipLine={(r, c) => { const m = metricOf({ pos_group: r, metric: c })!, t = targetOf(m); return [{ label: "per 90 each", value: f2(m.club_value) }, { label: "average club", value: f2(m.peer_mean) }, ...(m.target_z > 0.05 && t !== null ? [{ label: "target", value: f2(t) }] : [])]; }} {...p} />} />
        </div>
      )}

      {b && b.metrics.length > 0 && (
        <section className="card">
          <div className="filters">
            <div className="seg small-seg" style={{ gridColumn: "1 / -1" }} role="group" aria-label="Unit">{["", ...KEYS].map((k) => <button key={k} type="button" className={unit === k ? "on" : ""} aria-pressed={unit === k} onClick={() => go(club, k)}>{k ? UNITS[k] : "All units"}</button>)}</div>
            <label className="field">Oldest signing: {age}<input type="range" min={18} max={34} value={age} onChange={(e) => setAge(+e.target.value)} /></label>
            <label className="check"><input type="checkbox" checked={onlyBand} onChange={(e) => setOnlyBand(e.target.checked)} />Only priced below their fair range</label>
          </div>
        </section>
      )}
      {res.error && !base.error && <ErrorBox error={res.error} retry={res.retry} />}
      {b && b.metrics.length > 0 && !d && !res.error && <Skeleton shape="cards" />}
      {b && b.metrics.length > 0 && d && <Busy on={res.loading}>
        {d.status !== "ok" && <EmptyState action={unit ? <button type="button" className="btn" onClick={() => go(club, "")}>Show all units</button> : undefined}>{d.status === "no_profile" ? `Not enough minutes to judge ${club}'s ${UNITS[unit]?.toLowerCase() ?? "squad"}.` : `${club} ${unit ? `meet their target everywhere in ${UNITS[unit].toLowerCase()}` : "meet their target everywhere"}.`}</EmptyState>}
        {d.gaps.map((g) => {
          const m = metricOf(g), t = m ? targetOf(m) : null, group = g.pos_group as keyof typeof WHO, noun = NOUN[g.metric], who = `${poss(club)} ${WHO[group]}`;
          const styled = !!m && m.target_z > 0.05 && t !== null;
          return (
            <PlotCard key={`${g.pos_group}-${g.metric}`} title={`${UNITS[group]}: ${noun}`} from={STATS} asOf={dates.career} path={path}
              hook={`${who} average ${f2(g.club_value)} ${noun} per 90. ${styled ? `Their style needs ${f2(t!)}` : `The average club: ${f2(g.peer_mean)}`}`}
              table={g.candidates.length ? <DataTable rows={g.candidates} cols={["player", "squad", "pos_clean", "age_clean", g.metric, "actual_value_m", "predicted_value_m", "edge_z", "surplus_pct"]} phoneCols={["player", g.metric, "actual_value_m", "predicted_value_m"]} signed={["surplus_pct", "edge_z"]} caption={`Signings for ${noun}`} /> : undefined}
              draw={(p) => {
                const dots = m && <RangeDots club={club} clubZ={m.club_z} targetZ={m.target_z} clubValue={m.club_value} average={m.peer_mean} {...p} />;
                return p.width ? dots : (
                  <div className="stack" style={{ gap: 18 }}>
                    <div className="gap-top">
                      <p className="gap-say">{who} average <b>{f2(g.club_value)}</b> {noun} per 90 each. The average club gets {f2(g.peer_mean)}{styled ? `, and this style asks for ${f2(t!)}` : ""}.{g.archetype && <span className="small muted" style={{ display: "block", marginTop: 6, fontFamily: "Inter, sans-serif", fontWeight: 400 }}>Style: {g.archetype}</span>}</p>
                      {dots}
                    </div>
                    {g.candidates.length ? <><h3>Who could fix it</h3><div className="p-tiles">{g.candidates.map((r) => <PlayerTile key={String(r.player)} r={r} stat={{ value: cell(g.metric, r[g.metric]), label: noun }} />)}</div></>
                      : <p className="muted">Nobody above average at this is priced below their value with these filters. Raise the age{onlyBand ? " or include players inside their fair range" : ""}.</p>}
                  </div>);
              }} />
          );
        })}
      </Busy>}
    </>
  );
}
