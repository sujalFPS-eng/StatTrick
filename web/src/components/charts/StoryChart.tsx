import type { StoryChartData } from "../../lib/api";
import { eur, label, posPlural, short } from "../../lib/format";
import { eurTick } from "./axes";
import Butterfly from "./Butterfly";
import Dumbbell from "./Dumbbell";
import HeadlineBars from "./HeadlineBars";
import LabelledScatter from "./LabelledScatter";
import { statGroup, type ChartProps } from "./shared";
import Swarm from "./Swarm";
import ValueLines from "./ValueLines";

/** Draws the `chart` of a /stories item. */
export default function StoryChart({ chart: d, ...size }: { chart: StoryChartData } & ChartProps) {
  switch (d.type) {
    case "dumbbell": return <Dumbbell rows={d.rows} aLabel={d.a_label} bLabel={d.b_label} {...size} />;
    case "scatter": return <LabelledScatter points={d.points.map((p) => ({ ...p, sub: p.sub ?? undefined }))} picked={d.highlight.slice(0, 1)} labels={d.highlight.slice(1)} xLabel={d.x_label} yLabel={d.y_label} diagonal={d.diagonal ? "As expected" : undefined} {...size} />;
    case "butterfly": return <Butterfly left={d.left} right={d.right} rows={d.rows.map((r) => ({ ...r, key: r.stat, label: short(r.stat), group: statGroup(r.stat) }))} basis={d.basis_position ? posPlural(d.basis_position) : undefined} {...size} />;
    case "value": return <ValueLines series={d.series.map((s) => ({ name: s.player, points: s.points.map((p) => ({ x: p.date, y: p.value })), forecast: s.forecast && { x: s.forecast.date, y: s.forecast.value, low: s.forecast.low, high: s.forecast.high } }))} yLabel="Market price" yFormat={eurTick} tipFormat={eur} {...size} />;
    case "bars": return <HeadlineBars rows={d.rows} highlight={d.highlight} valueLabel={d.value_label} {...size} />;
    case "swarm": return <Swarm points={d.points.map((p) => ({ ...p, squad: p.squad ?? undefined }))} picked={d.picked} xLabel={d.x_label ?? label(d.stat ?? "")} sizeLabel="market price" sizeFormat={eur} tipFormat={(v) => v.toFixed(1)} {...size} />;
  }
}
