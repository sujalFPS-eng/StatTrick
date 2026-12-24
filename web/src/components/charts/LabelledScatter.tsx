import Frame, { legend, NoChart, T, type LegendItem, type Mark } from "./Frame";
import { axis, Grid, leftMargin, numTick, type Format } from "./axes";
import { lower, fitName, fitText, placeLabels, textWidth } from "./geometry";
import { useChart, type ChartProps, type ChartTheme, roomy } from "./shared";

/** tone colours a dot: "under" blue, "over" orange, "fair" grey. Left out, dots are blue (or grey once some are picked). */
export interface ScatterPoint { name: string; sub?: string; x: number; y: number; tone?: "under" | "fair" | "over"; r?: number; hollow?: boolean; note?: string }
interface Props extends ChartProps {
  points: ScatterPoint[]; xLabel: string; yLabel: string; xFormat?: Format; yFormat?: Format;
  /** Named line where y = x. Both axes then share one scale. */
  diagonal?: string;
  /** Words for the areas above and below the diagonal. */
  sides?: [string, string];
  vline?: { x: number; label: string };
  log?: boolean;
  /** Names to label, most important first; the first is always drawn. Default: the five highest. */
  labels?: string[];
  /** Coloured as series 1 to 4 and always named. */
  picked?: string[];
  /** Ring round one dot (master and detail). */
  selected?: string | null;
  toneLabels?: Partial<Record<"under" | "fair" | "over", string>>; legendExtra?: LegendItem[];
  /** Start the axes at 0. On by default. */
  zero?: boolean | { x?: boolean; y?: boolean }; xMax?: number;
  onPick?: (name: string) => void;
}
const toneColor = (p: ScatterPoint, t: ChartTheme, some: boolean) => (p.tone === "under" ? t.under : p.tone === "over" ? t.over : p.tone === "fair" || some ? t.context : t.series[0]);

/** One dot per player with the ones that matter named. */
export default function LabelledScatter({ points, xLabel, yLabel, xFormat = numTick, yFormat = numTick, diagonal, sides, vline, log, labels, picked = [], selected, toneLabels, legendExtra = [], zero = true, xMax, onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  if (!points.length) return <NoChart>No players have both values recorded.</NoChart>;
  const phone = W < 560, z = typeof zero === "boolean" ? { x: zero, y: zero } : { x: true, y: true, ...zero };
  const chosen = picked.map((n) => points.find((p) => p.name === n)).filter((p): p is ScatterPoint => !!p);
  const items: LegendItem[] = [...chosen.map((p) => ({ label: p.name, color: t.series[picked.indexOf(p.name)], shape: "dot" as const })),
    ...(["under", "fair", "over"] as const).filter((k) => toneLabels?.[k] && points.some((p) => p.tone === k)).map((k) => ({ label: toneLabels![k]!, color: toneColor({ tone: k } as ScatterPoint, t, true), shape: "dot" as const })), ...legendExtra];
  const lg = legend(items, W, t.ink2);
  const H = c.H ?? (phone ? 360 : roomy(W, 440)) + lg.h, top = lg.h + 30, B = 44;
  const xs = points.map((p) => p.x), ys = points.map((p) => p.y), n = phone ? 4 : 6;
  const both = diagonal !== undefined ? axis([...xs, ...ys], phone ? 4 : 5, { zero: z.x && !log, log }) : null;
  const ax = both ?? axis([...xs, ...(vline ? [vline.x] : []), ...(xMax ? [xMax] : [])], n, { zero: z.x && !log, log }), ay = both ?? axis(ys, 5, { zero: z.y && !log, log });
  const L = leftMargin(ay, yFormat), box = { l: L, r: W - 24, t: top, b: H - B };
  const X = ax.scale(L, box.r), Y = ay.scale(box.b, top), rOf = (p: ScatterPoint) => (picked.includes(p.name) ? 8 : p.r ?? (chosen.length || points.length > 60 ? 4 : 6));
  const names = [...chosen.map((p) => p.name), ...(labels ?? (chosen.length ? [] : [...points].sort((a, b) => b.y - a.y).slice(0, 5).map((p) => p.name)))];
  const ranked = [...points].sort((a, b) => (names.indexOf(a.name) + 1 || 999) - (names.indexOf(b.name) + 1 || 999));
  const avoid = [];
  if (vline) avoid.push({ x: X(vline.x) - 1, y: top, w: 2, h: box.b - top }, { x: X(vline.x) - textWidth(vline.label, 12, 600) - 10, y: top, w: textWidth(vline.label, 12, 600) + 10, h: 20 });
  if (sides) avoid.push({ x: L, y: top, w: textWidth(sides[0], 13, 700) + 16, h: 24 }, { x: box.r - textWidth(sides[1], 13, 700) - 16, y: box.b - 26, w: textWidth(sides[1], 13, 700) + 16, h: 24 });
  const dLab = diagonal && fitText(diagonal, 140, 12, 600), ang = both ? Math.atan2(Y(both.hi) - Y(both.lo), X(both.hi) - X(both.lo)) : 0;
  if (dLab) for (let d = 8; d < textWidth(dLab, 12, 600) + 16; d += 12) avoid.push({ x: box.r - d * Math.cos(ang) - 9, y: top - d * Math.sin(ang) - 18, w: 18, h: 18 });      // the line's own label, tilted
  const placed = placeLabels(ranked.map((p) => ({ x: X(p.x), y: Y(p.y), r: rOf(p) + (selected === p.name ? 6 : 0), must: picked.includes(p.name) || p.name === labels?.[0], text: names.includes(p.name) ? fitName(p.name, phone ? 110 : 160, 12, picked.includes(p.name) ? 700 : 600) : undefined })),
    { x: L, y: top - 6, w: W - L, h: box.b - top + 4 }, 12, 700, avoid);
  const order = [...points].sort((a, b) => a.x - b.x || a.y - b.y);
  const marks: Mark[] = order.map((p) => ({ x: X(p.x), y: Y(p.y), pick: p.name, tip: { title: p.name, note: [p.sub, p.note].filter(Boolean).join(" · ") || undefined,
    lines: [{ label: lower(xLabel), value: xFormat(p.x) }, { label: lower(yLabel), value: yFormat(p.y) }] } }));
  const draw = [...points].sort((a, b) => picked.indexOf(a.name) - picked.indexOf(b.name));
  return (
    <Frame c={c} H={H} marks={marks} onPick={onPick} label={`${yLabel} against ${lower(xLabel)} for ${points.length} players${names.length ? `, naming ${names.slice(0, 8).join(", ")}` : ""}.`}>
      {(on) => (
        <>
          {lg.node}
          <Grid t={t} x={ax} y={ay} X={X} Y={Y} fx={xFormat} fy={yFormat} box={box} xLabel={xLabel} yLabel={yLabel} />
          {both && <g>
            <line x1={X(both.lo)} y1={Y(both.lo)} x2={X(both.hi)} y2={Y(both.hi)} stroke={t.axis} strokeWidth="1.5" strokeDasharray="6 4" />
            <g transform={`translate(${box.r - 8} ${top + ((8 * (box.b - top)) / (box.r - L)) - 9}) rotate(${(ang * 180) / Math.PI})`}><T x={0} y={0} anchor="end" weight={600} fill={t.ink2} halo={t.surface}>{dLab}</T></g>
          </g>}
          {vline && <g><line x1={X(vline.x)} x2={X(vline.x)} y1={top} y2={box.b} stroke={t.axis} strokeWidth="1.5" strokeDasharray="6 4" /><T x={X(vline.x) - 6} y={top + 9} anchor={X(vline.x) > W / 2 ? "end" : "start"} weight={600} fill={t.ink2} halo={t.surface}>{X(vline.x) > W / 2 ? vline.label : `  ${vline.label}`}</T></g>}
          {draw.map((p) => {
            const k = picked.indexOf(p.name), col = k >= 0 ? t.series[k] : toneColor(p, t, chosen.length > 0), hi = on !== null && order[on] === p, r = (rOf(p) + (hi ? 2 : 0)) * Math.max(0.01, c.grow);
            return (
              <g key={p.name}>
                {selected === p.name && <circle cx={X(p.x)} cy={Y(p.y)} r={r + 5} fill="none" stroke={t.ink} strokeWidth="2" />}
                {p.hollow ? <circle cx={X(p.x)} cy={Y(p.y)} r={Math.max(0, r - 1)} fill={t.surface} stroke={col} strokeWidth="2" />
                  : <circle cx={X(p.x)} cy={Y(p.y)} r={r} fill={col} fillOpacity={hi || k >= 0 ? 1 : 0.85} stroke={t.surface} strokeWidth={rOf(p) > 4 ? 2 : 1} />}
              </g>
            );
          })}
          {sides && <g><T x={L + 8} y={top + 12} size={13} weight={700} fill={t.ink2} halo={t.surface}>{sides[0]}</T><T x={box.r - 8} y={box.b - 14} size={13} weight={700} anchor="end" fill={t.ink2} halo={t.surface}>{sides[1]}</T></g>}
          {placed.map((l) => <T key={l.i} x={l.x} y={l.y} anchor={l.anchor} weight={picked.includes(ranked[l.i].name) ? 700 : 600} fill={t.ink} halo={t.surface}>{l.text}</T>)}
        </>
      )}
    </Frame>
  );
}
