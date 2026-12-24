import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { enc, url, useApi, type Compare, type Gaps, type PlayerDetail, type Row, type Screener, type Stories, type StudioData, type Team, type ValueHistory } from "../lib/api";
import { eur, posPlural, short, UNITS, POS_UNIT } from "../lib/format";
import * as C from "../components/charts";
import ChartCard from "../components/ChartCard";
import DataTable from "../components/DataTable";
import PageHeader, { Freshness, SiblingTabs } from "../components/PageHeader";
import { EmptyState, ErrorBox, Skeleton } from "../components/Status";

/* Dev only (/__charts): every chart with real API data. ?w=1080 draws them at export size; ?night=1 uses the night theme. */
interface Race { parts: { key: string; label: string; has_data: boolean }[]; rows: Record<string, number | string>[] }
interface Method { model_metrics: { forecast: Record<string, number> }; feature_importance: { models: Record<string, { factors: { name: string; perm_r2_drop: number }[] }> } }
const n = (r: Row, k: string) => r[k] as number, SAKA = "Bukayo Saka", YAMAL = "Lamine Yamal", PALMER = "Cole Palmer";

export default function Gallery() {
  const nav = useNavigate(), q = new URLSearchParams(window.location.search), night = q.has("night");
  const big = q.get("w") ? { width: +q.get("w")!, fontScale: 2.4 } : {};
  const saka = useApi<PlayerDetail>(url(`/players/${enc(SAKA)}`)).data, raya = useApi<PlayerDetail>(url("/players/David%20Raya")).data;
  const cmp = useApi<Compare>(url("/compare", { player: [SAKA, YAMAL] })).data, cmp3 = useApi<Compare>(url("/compare", { player: [SAKA, YAMAL, PALMER] })).data, mixed = useApi<Compare>(url("/compare", { player: [SAKA, "David Raya"] })).data;
  const team = useApi<Team>(url("/clubs/Arsenal")).data, gaps = useApi<Gaps>(url("/clubs/Arsenal/gaps")).data, hull = useApi<Gaps>(url("/clubs/Hull%20City/gaps")).data;
  const scr = useApi<Screener>(url("/screener", { limit: 200 })).data, race = useApi<Race>(url("/ballon-dor", { limit: 30 })).data, meth = useApi<Method>(url("/methodology")).data;
  const sakaV = useApi<ValueHistory>(url(`/players/${enc(SAKA)}/value-history`)).data, val = useApi<StudioData>(url("/studio/data", { player: [SAKA, YAMAL, PALMER, "Phil Foden"], chart: "value" })).data;
  const swarm = useApi<StudioData>(url("/studio/data", { player: [SAKA, YAMAL, "Bradley Barcola"], stat: ["xg_per90"], chart: "swarm" })).data, cbs = useApi<StudioData>(url("/studio/data", { player: ["William Saliba"], stat: ["clr_per90"], chart: "swarm" })).data;
  const pool = useApi<StudioData>(url("/studio/data", { player: ["Erling Haaland", "Harry Kane"], stat: ["xg_per90", "xag_per90"], chart: "scatter" })).data, line = useApi<StudioData>(url("/studio/data", { player: [SAKA, PALMER], stat: ["prgc_per90"], chart: "line" })).data;
  const bars = useApi<StudioData>(url("/studio/data", { player: [SAKA, YAMAL], stat: ["xg_per90", "prgc_per90"], chart: "percentile" })).data, stories = useApi<Stories>(url("/stories")).data;
  const [picked, setPicked] = useState<string[]>([]);
  const open = (p: string) => nav(`/player/${enc(p)}`);
  const pizza = (d: PlayerDetail) => { const gk = d.profile.pos_clean === "GK"; return d.stats.filter((s) => (gk ? ["saves_per90", "psxg_net_per90", "prgp_per90", "clr_per90", "aer_won_per90"].includes(s.stat) : !["saves_per90", "psxg_net_per90"].includes(s.stat))).map((s) => ({ stat: s.stat, label: short(s.stat), group: C.statGroup(s.stat, d.profile.pos_clean), pct: s.percentile, value: s.value })); };
  const fly = (d: Compare) => { const [a, b] = d.players; return { left: String(a.player), right: String(b.player), basis: posPlural(d.basis_position), rows: Object.keys(d.percentiles_all[String(a.player)]).filter((s) => !["saves_per90", "psxg_net_per90"].includes(s)).map((s) => ({ key: s, label: short(s), group: C.statGroup(s), l: d.percentiles_all[String(a.player)][s], r: d.percentiles_all[String(b.player)][s], lv: a[s] as number | null, rv: b[s] as number | null })) }; };
  const tone = (r: Row) => (r.outside_band === 1 ? "under" : r.outside_band === -1 ? "over" : "fair") as "under" | "over" | "fair";
  const metrics = gaps ? [...new Set(gaps.metrics.map((m) => m.metric))] : [];
  const zones = (g: Gaps) => (["GK", "DEF", "MID", "ATT"] as const).map((k) => { const ms = g.metrics.filter((m) => m.pos_group === k); return { key: k, label: UNITS[k], score: ms.length ? -ms.reduce((a, m) => a + m.gap, 0) / ms.length : null }; });
  const cards: [string, React.ReactNode][] = [
    ["Pizza", saka && <C.Pizza slices={pizza(saka)} name={SAKA} basis="wingers" {...big} />],
    ["Pizza keeper", raya && <C.Pizza slices={pizza(raya)} name="David Raya" basis="goalkeepers" {...big} />],
    ["Pizza with blanks", saka && <C.Pizza slices={pizza(saka).map((s, i) => (i % 4 ? s : { ...s, pct: null }))} name={SAKA} {...big} />],
    ["Swarm", swarm && <C.Swarm points={swarm.points!} picked={swarm.players} xLabel="xG / 90" onPick={open} {...big} />],
    ["Swarm, 300 centre-backs", cbs && <C.Swarm points={cbs.points!} picked={cbs.players} xLabel="Clearances / 90" onPick={open} {...big} />],
    ["Swarm as age strip", team && <C.Swarm rows={["Goalkeeping", "Defence", "Midfield", "Attack"]} band={{ from: 24, to: 28, label: "Peak years" }} points={team.rows.map((r) => ({ player: String(r.player), x: n(r, "age_clean"), size: n(r, "actual_value_m"), row: UNITS[POS_UNIT[String(r.pos_clean)]] }))} xLabel="Age" tipFormat={(v) => v.toFixed(1)} sizeLabel="market price" sizeFormat={eur} onPick={open} {...big} />],
    ["Butterfly", cmp && <C.Butterfly {...fly(cmp)} {...big} />],
    ["Butterfly, winger against keeper", mixed && <C.Butterfly {...fly(mixed)} {...big} />],
    ["Dumbbell", scr && <C.Dumbbell rows={scr.rows.slice(0, 10).map((r) => ({ name: String(r.player), sub: String(r.squad), a: n(r, "actual_value_m"), b: n(r, "predicted_value_m"), low: n(r, "pred_value_low_m"), high: n(r, "predicted_value_m") * 1.4 }))} aLabel="Market price" bLabel="Model price" onPick={open} {...big} />],
    ["Dumbbell, arrows and log", team && <C.Dumbbell arrow rows={team.rows.filter((r) => r.forecast_value_m != null).map((r) => ({ name: String(r.player), a: n(r, "actual_value_m"), b: n(r, "forecast_value_m") }))} aLabel="Now" bLabel="In 12 months" onPick={open} {...big} />],
    ["BubbleMap", scr && <C.BubbleMap points={scr.rows.map((r) => ({ name: String(r.player), sub: String(r.squad), x: n(r, "age_clean"), y: n(r, "edge_z"), size: n(r, "actual_value_m"), flag: n(r, "forecast_change_pct") > 0 }))} xLabel="Age" yLabel="Gap score" flagLabel="Forecast to rise" corner="Younger, bigger gap" xFormat={(v) => String(+v.toFixed(1))} onPick={open} {...big} />],
    ["LabelledScatter, race", race && <C.LabelledScatter points={race.rows.map((r) => ({ name: String(r.player_name), sub: String(r.team_title), x: +r.xG + +r.xA, y: +r.g_plus_a }))} diagonal="As expected" sides={["Running hot", "Running cold"]} xLabel="Expected goals + assists" yLabel="Goals + assists" {...big} />],
    ["LabelledScatter, squad", team && <C.LabelledScatter points={team.rows.map((r) => ({ name: String(r.player), x: n(r, "predicted_value_m"), y: n(r, "actual_value_m"), tone: tone(r) }))} diagonal="Fair price" sides={["Overpriced", "Underpriced"]} toneLabels={{ under: "Below fair range", fair: "Fair", over: "Above fair range" }} xLabel="Model price" yLabel="Market price" xFormat={C.eurTick} yFormat={C.eurTick} onPick={open} {...big} />],
    ["LabelledScatter, pool", pool && <C.LabelledScatter points={pool.points!.map((p) => ({ name: p.player, sub: p.squad, x: p.x, y: p.y! }))} picked={pool.players} xLabel="xG / 90" yLabel="xA / 90" onPick={open} {...big} />],
    ["Treemap", team && <C.Treemap items={team.rows.map((r) => ({ name: String(r.player), group: UNITS[POS_UNIT[String(r.pos_clean)]], value: n(r, "actual_value_m"), tone: r.outside_band as -1 | 0 | 1 }))} onPick={open} {...big} />],
    ["PitchMap, squad", team && <C.PitchMap mode="squad" players={team.rows.map((r) => ({ name: String(r.player), value: n(r, "actual_value_m"), slot: String(r.tm_sub_position) }))} onPick={open} {...big} />],
    ["PitchMap, units", gaps && <C.PitchMap mode="units" zones={zones(gaps)} selected="DEF" {...big} />],
    ["PitchMap, missing units", hull && <C.PitchMap mode="units" zones={zones(hull)} {...big} />],
    ["HeatGrid, gaps", gaps && <C.HeatGrid scale="diverging" rows={["GK", "DEF", "MID", "ATT"].map((k) => ({ key: k, label: UNITS[k], short: k }))} cols={metrics.map((m) => ({ key: m, label: short(m) }))} value={(r, c) => { const m = gaps.metrics.find((x) => x.pos_group === r && x.metric === c); return m ? -m.gap : null; }} {...big} />],
    ["HeatGrid, percentiles", cmp3 && <C.HeatGrid scale="sequential" missing="Not recorded" rows={cmp3.players.map((p) => ({ key: String(p.player), label: String(p.player) }))} cols={Object.keys(C.STAT_GROUP).filter((s) => C.STAT_GROUP[s] !== "Shot-stopping").map((s) => ({ key: s, label: short(s) }))} value={(r, c) => cmp3.percentiles_all[r][c]} {...big} />],
    ["RaceStack", race && <C.RaceStack rows={race.rows.slice(0, 10).map((r) => ({ name: String(r.player_name), club: String(r.team_title), total: +r.race_score, parts: race.parts.filter((p) => p.has_data).map((p) => ({ key: p.key, label: p.label, points: +r[`points_${p.key}`] })) }))} {...big} />],
    ["ContractRunway", team && <C.ContractRunway rows={team.rows.filter((r) => r.contract_years_left != null).map((r, i) => ({ name: String(r.player), years: i === 0 ? 0.6 : n(r, "contract_years_left"), age: n(r, "age_clean") }))} onPick={open} {...big} />],
    ["FactorBars, why this price", saka?.why && <C.FactorBars {...C.whyFactors(saka.why)} {...big} />],
    ["FactorBars, share", meth && <C.FactorBars factors={meth.feature_importance.models.A.factors.map((f) => ({ name: f.name, label: C.FACTOR_LABELS[f.name] ?? f.name, value: f.perm_r2_drop }))} {...big} />],
    ["AccuracyBars", meth?.model_metrics.forecast?.within_25pct != null && <C.AccuracyBars rows={[{ label: "Within 10%", value: meth.model_metrics.forecast.within_10pct }, { label: "Within 25%", value: meth.model_metrics.forecast.within_25pct, marker: { value: meth.model_metrics.forecast.no_change_within_25pct, label: "If we'd guessed no change" } }, { label: "Within 50%", value: meth.model_metrics.forecast.within_50pct }]} {...big} />],
    ["ValueLines, one with forecast", sakaV && saka && <C.ValueLines series={[{ name: SAKA, points: sakaV.points.map((p) => ({ x: p.date, y: p.value_m })), forecast: { x: "2027-06-03", y: saka.profile.forecast_value_m!, low: saka.profile.forecast_low_m, high: saka.profile.forecast_high_m } }]} {...big} />],
    ["ValueLines, four", val && <C.ValueLines series={val.series!.map((s) => ({ name: s.player, points: s.points.map((p) => ({ x: p.date!, y: p.value })) }))} yLabel="Market price" {...big} />],
    ["ValueLines, seasons", line && <C.ValueLines kind="steps" series={line.series!.map((s) => ({ name: s.player, points: s.points.map((p) => ({ x: p.season!, y: p.value })) }))} yLabel="Prog. carries / 90" yFormat={C.numTick} tipFormat={(v) => v.toFixed(2)} {...big} />],
    ["HeadlineBars", race && <C.HeadlineBars rows={[...race.rows].sort((a, b) => +b.g_plus_a_per90 - +a.g_plus_a_per90).slice(0, 10).map((r) => ({ name: String(r.player_name), sub: String(r.team_title), value: +(+r.g_plus_a_per90).toFixed(2) }))} valueLabel="Goals + assists per 90" {...big} />],
    ["StatBars", bars && <C.StatBars mode="percentile" stats={bars.stats.map((s) => ({ key: s, label: short(s) }))} rows={bars.rows!.map((r) => ({ player: r.player, values: r.percentiles }))} {...big} />],
    ["Radar", cmp && <C.Radar axes={cmp.radar.stats.map(short)} series={Object.entries(cmp.radar.percentiles).map(([name, values]) => ({ name, values }))} {...big} />],
    ["RangeDots", gaps && <>{gaps.gaps.map((g) => { const m = gaps.metrics.find((x) => x.metric === g.metric && x.pos_group === g.pos_group)!; return <C.RangeDots key={g.metric + g.pos_group} club="Arsenal" clubZ={m.club_z} targetZ={m.target_z} clubValue={m.club_value} average={m.peer_mean} {...big} />; })}</>],
    ["Sparkline", <C.Sparkline key="s" values={[0.2, 0.3, null, 0.4, 0.35, 0.6]} label="Rising" />],
    ...(stories?.stories.map((s) => [s.hook, <C.StoryChart key={s.id} chart={s.chart} {...big} />] as [string, React.ReactNode]) ?? []),
  ];
  const only = q.get("only");
  return (
    <C.ChartThemeContext value={night ? C.NIGHT : C.LIGHT}>
      <PageHeader title="Charts" eyebrow="Dev only" tone="blue" motif="goal" finding="Every chart, drawn with live data." actions={<><Freshness /><SiblingTabs group="clubs" club="Arsenal" /></>} />
      <div className={big.width ? "stack" : "grid wide"}>
        {cards.filter(([t]) => !only || t.toLowerCase().includes(only.toLowerCase())).map(([title, node]) => (
          <ChartCard key={title} title={title} className={night ? "night" : ""} table={<p>Table goes here.</p>}>{node || <Skeleton />}</ChartCard>
        ))}
      </div>
      {!only && scr && <section className="card"><h2>DataTable</h2>
        <DataTable rows={scr.rows} cols={["player", "squad", "pos_clean", "age_clean", "contract_years_left", "actual_value_m", "predicted_value_m", "edge_z", "surplus_value_m", "forecast_change_pct", "league", "pred_value_low_m"]} hidden={["league", "pred_value_low_m"]} phoneCols={["player", "actual_value_m", "predicted_value_m", "edge_z"]}
          signed={["edge_z", "surplus_value_m", "forecast_change_pct"]} bars={{ edge_z: 4 }} initialSort={{ col: "edge_z", dir: "desc" }} rank caption="Screener" selected={picked} onSelect={(p, on) => setPicked(on ? [...picked, p] : picked.filter((x) => x !== p))} onRemove={() => {}} /></section>}
      {!only && <><ErrorBox error="request failed" retry={() => {}} /><EmptyState action={<button type="button" className="btn">Do the fix</button>}>Nothing saved yet.</EmptyState><Skeleton shape="table" /></>}
    </C.ChartThemeContext>
  );
}
