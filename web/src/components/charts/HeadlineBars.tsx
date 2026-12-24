import Frame, { NoChart, T, type Mark } from "./Frame";
import { numTick, type Format } from "./axes";
import { lower, barPath, fitText, linear, textWidth } from "./geometry";
import { useChart, type ChartProps } from "./shared";

export interface HeadlineRow { name: string; value: number; sub?: string; pick?: string }
/** One ranked bar per row. `highlight` keeps some blue and greys the rest. */
export default function HeadlineBars({ rows, valueLabel, format = numTick, highlight, onPick, ...size }: { rows: HeadlineRow[]; valueLabel: string; format?: Format; highlight?: string[]; onPick?: (id: string) => void } & ChartProps) {
  const c = useChart(size), { W, theme: t } = c;
  if (!rows.length) return <NoChart>Nothing to rank yet.</NoChart>;
  const rowH = 32, L = Math.min(W * 0.45, Math.max(...rows.map((r) => Math.max(textWidth(r.name, 13, 600), textWidth(r.sub ?? "", 11)))) + 14);
  const R = Math.max(...rows.map((r) => textWidth(format(r.value), 13, 700))) + 12, X = linear(0, Math.max(...rows.map((r) => r.value), 1e-9), L, W - R);
  const marks: Mark[] = rows.map((r, i) => ({ x: 0, y: i * rowH, w: W, h: rowH, pick: r.pick ?? r.name, tip: { title: r.name, note: r.sub, lines: [{ label: lower(valueLabel), value: format(r.value) }] } }));
  return (
    <Frame c={c} H={rows.length * rowH + 4} marks={marks} onPick={onPick} label={`${valueLabel}: ${rows.map((r) => `${r.name} ${format(r.value)}`).join(", ")}`}>
      {(on) => rows.map((r, i) => {
        const y = i * rowH + rowH / 2, x1 = X(Math.max(0, r.value) * c.grow);
        return (
          <g key={r.name}>
            {on === i && <rect x={0} y={i * rowH} width={W} height={rowH} rx="6" fill={t.soft} fillOpacity="0.4" />}
            <T x={0} y={y - (r.sub ? 7 : 0)} size={13} weight={600} fill={t.ink}>{fitText(r.name, L - 10, 13, 600)}</T>
            {r.sub && <T x={0} y={y + 8} size={11} fill={t.ink2}>{fitText(r.sub, L - 10, 11)}</T>}
            <path d={barPath(L, Math.max(x1, L + 2), y - 9, 18)} fill={!highlight || highlight.includes(r.name) ? t.series[0] : t.context} />
            <T x={x1 + 8} y={y} size={13} weight={700} fill={t.ink}>{format(r.value)}</T>
          </g>
        );
      })}
    </Frame>
  );
}
