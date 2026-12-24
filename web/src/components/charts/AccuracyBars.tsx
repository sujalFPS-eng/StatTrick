import Frame, { T, type Mark } from "./Frame";
import { barPath, linear, textWidth } from "./geometry";
import { useChart, type ChartProps } from "./shared";

/** value and marker are shares, 0 to 1. */
export interface AccuracyRow { label: string; value: number; marker?: { value: number; label: string } }
/** Shares of 100% on a full track, each with an optional dashed benchmark. */
export default function AccuracyBars({ rows, ...size }: { rows: AccuracyRow[] } & ChartProps) {
  const c = useChart(size), { W, theme: t } = c, X = linear(0, 1, 0, W - 50), pc = (v: number) => `${Math.round(v * 100)}%`;
  let y = 0;
  const at = rows.map((r) => { const p = y; y += 50 + (r.marker ? 22 : 0); return p; });
  const marks: Mark[] = rows.map((r, i) => ({ x: 0, y: at[i], w: W, h: 48, tip: { title: r.label, lines: [{ label: "", value: pc(r.value) }, ...(r.marker ? [{ label: r.marker.label, value: pc(r.marker.value) }] : [])] } }));
  return (
    <Frame c={c} H={y} marks={marks} label={rows.map((r) => `${r.label}: ${pc(r.value)}${r.marker ? ` (${r.marker.label}: ${pc(r.marker.value)})` : ""}`).join(". ")}>
      {() => rows.map((r, i) => (
        <g key={r.label}>
          <T x={0} y={at[i] + 10} size={13} weight={600} fill={t.ink}>{r.label}</T>
          <rect x={0} y={at[i] + 22} width={W - 50} height="18" rx="4" fill={t.track} />
          <path d={barPath(0, X(r.value * c.grow), at[i] + 22, 18)} fill={t.series[0]} />
          <T x={W} y={at[i] + 31} anchor="end" size={14} weight={700} fill={t.ink}>{pc(r.value)}</T>
          {r.marker && <g><line x1={X(r.marker.value)} x2={X(r.marker.value)} y1={at[i] + 17} y2={at[i] + 47} stroke={t.surface} strokeWidth="4" /><line x1={X(r.marker.value)} x2={X(r.marker.value)} y1={at[i] + 17} y2={at[i] + 47} stroke={t.ink} strokeWidth="1.5" strokeDasharray="4 3" />
            {(() => { const s = `${r.marker.label}: ${pc(r.marker.value)}`, x = X(r.marker.value), left = x + 6 + textWidth(s) > W; return <T x={x + (left ? -6 : 6)} anchor={left ? "end" : "start"} y={at[i] + 52} fill={t.ink2}>{s}</T>; })()}</g>}
        </g>
      ))}
    </Frame>
  );
}
