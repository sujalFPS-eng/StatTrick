import type { StudioData } from "../../lib/api";
import { cell, eur, label, posPlural, short } from "../../lib/format";
import { eurTick, numTick, type Format } from "./axes";
import Butterfly from "./Butterfly";
import HeatGrid from "./HeatGrid";
import LabelledScatter from "./LabelledScatter";
import Pizza from "./Pizza";
import Radar from "./Radar";
import { surname } from "./geometry";
import { statGroup, type ChartProps } from "./shared";
import StatBars from "./StatBars";
import Swarm from "./Swarm";
import ValueLines from "./ValueLines";

const ticks = (stat: string): Format => (stat.endsWith("_m") ? eurTick : numTick);
/** Draws any /studio/data answer. `d.chart` may differ from what was asked; show `d.notes` beside it. */
export default function StudioChart({ data: d, onPick, ...size }: { data: StudioData; onPick?: (player: string) => void } & ChartProps) {
  const rows = d.rows ?? [], [s0, s1] = d.stats, basis = posPlural(d.basis_position), pct = d.chart === "percentile";
  switch (d.chart) {
    case "pizza": return <Pizza name={d.players[0]} basis={basis} slices={d.stats.map((s) => ({ stat: s, label: short(s), group: statGroup(s, d.basis_position), pct: rows[0]?.percentiles[s] ?? null, value: rows[0]?.values[s] }))} {...size} />;
    case "butterfly": return <Butterfly left={d.players[0]} right={d.players[1]} basis={basis} rows={d.stats.map((s) => ({ key: s, label: short(s), group: statGroup(s, d.basis_position), l: rows[0].percentiles[s], r: rows[1].percentiles[s], lv: rows[0].values[s], rv: rows[1].values[s] }))} {...size} />;
    case "swarm": return <Swarm points={d.points ?? []} picked={d.players} xLabel={label(s0)} xFormat={ticks(s0)} tipFormat={(v) => cell(s0, v)} onPick={onPick} {...size} />;
    case "value": return <ValueLines series={(d.series ?? []).map((s) => ({ name: s.player, points: s.points.map((p) => ({ x: p.date!, y: p.value })) }))} yLabel="Market price" yFormat={eurTick} tipFormat={eur} {...size} />;
    case "line": return <ValueLines kind="steps" series={(d.series ?? []).map((s) => ({ name: s.player, points: s.points.map((p) => ({ x: p.season!, y: p.value })) }))} yLabel={label(s0)} yFormat={numTick} tipFormat={(v) => v.toFixed(2)} {...size} />;
    case "scatter": return <LabelledScatter points={(d.points ?? []).filter((p) => p.y !== undefined).map((p) => ({ name: p.player, sub: p.squad, x: p.x, y: p.y! }))} picked={d.players} xLabel={label(s0)} yLabel={label(s1)} xFormat={ticks(s0)} yFormat={ticks(s1)} onPick={onPick} {...size} />;
    case "radar": return <Radar axes={d.stats.map(short)} series={rows.map((r) => ({ name: r.player, values: d.stats.map((s) => r.percentiles[s] ?? 0) }))} {...size} />;
    // bars for every player and stat don't fit a video, and dropping some would leave the headline unproven: a coloured grid holds them all
    default: if (size.width && size.height && rows.length > 1 && d.stats.length * (30 + rows.length * 22) > size.height / (size.fontScale ?? 1))
      return <HeatGrid scale="sequential" missing="Not recorded" rows={rows.map((r) => ({ key: r.player, label: r.player, short: surname(r.player) }))} cols={d.stats.map((s) => ({ key: s, label: short(s) }))} value={(r, s) => rows.find((x) => x.player === r)?.percentiles[s] ?? null}
        text={pct ? undefined : (r, s) => { const v = rows.find((x) => x.player === r)?.values[s]; return v == null ? "–" : cell(s, v); }} basis={d.basis_position ? basis : "players in their own position"} {...size} />;
      return <StatBars mode={pct ? "percentile" : "value"} stats={d.stats.map((s) => ({ key: s, label: label(s) }))} rows={rows.map((r) => ({ player: r.player, values: pct ? r.percentiles : r.values }))} format={(s, v) => cell(s, v)} {...size} />;
  }
}
