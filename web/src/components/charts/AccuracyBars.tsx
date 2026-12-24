import Frame, { T, type Mark } from "./Frame";
import { barPath, linear, textWidth } from "./geometry";
import { fitRows, useChart, type ChartProps } from "./shared";

/** value and marker are shares, 0 to 1. */
export interface AccuracyRow { label: string; value: number; marker?: { value: number; label: string } }
const pc = (v: number) => `${Math.round(v * 100)}%`;
/** Shares of 100% on a full track, each with an optional dashed benchmark. A video of a single share draws a hundred dots instead. */
export default function AccuracyBars({ rows, ...size }: { rows: AccuracyRow[] } & ChartProps) {
  const c = useChart(size), { W, theme: t } = c, X = linear(0, 1, 0, W - 50), one = rows.length === 1 ? rows[0] : null, need = (r: AccuracyRow) => 50 + (r.marker ? 22 : 0);
  if (c.fixed && c.H && one) {
    const got = Math.round(one.value * 100), step = Math.min(W, c.H - 60) / 10, x0 = (W - step * 10) / 2;
    return (
      <Frame c={c} H={step * 10 + 58} label={`${one.label}: ${pc(one.value)}`}>
        {() => (
          <>
            {Array.from({ length: 100 }, (_, i) => <circle key={i} cx={x0 + (i % 10 + 0.5) * step} cy={(Math.floor(i / 10) + 0.5) * step} r={step * 0.38} fill={i < got * c.grow ? t.series[0] : t.track} stroke={i < got * c.grow ? "none" : t.grid} />)}
            <T x={W / 2} y={step * 10 + 20} anchor="middle" size={15} weight={700} fill={t.ink} o={c.reveal}>{`${got} of every 100`}</T>
            {one.marker && <T x={W / 2} y={step * 10 + 42} anchor="middle" fill={t.ink2}>{`${one.marker.label}: ${pc(one.marker.value)}`}</T>}
          </>
        )}
      </Frame>
    );
  }
  const all = rows.reduce((a, r) => a + need(r), 0), k = c.fixed && c.H ? Math.max(1, Math.min(1.6, fitRows(c, 1, all, 0, all * 1.6).rowH / all)) : 1, bh = 18 * k;
  let y = 0;
  const at = rows.map((r) => { const p = y; y += need(r) * k; return p; });
  const marks: Mark[] = rows.map((r, i) => ({ x: 0, y: at[i], w: W, h: 48 * k, tip: { title: r.label, lines: [{ label: "", value: pc(r.value) }, ...(r.marker ? [{ label: r.marker.label, value: pc(r.marker.value) }] : [])] } }));
  return (
    <Frame c={c} H={y} marks={marks} label={rows.map((r) => `${r.label}: ${pc(r.value)}${r.marker ? ` (${r.marker.label}: ${pc(r.marker.value)})` : ""}`).join(". ")}>
      {() => rows.map((r, i) => {
        const b = at[i] + 22, x = r.marker ? X(r.marker.value) : 0, s = r.marker && `${r.marker.label}: ${pc(r.marker.value)}`, left = !!s && x + 6 + textWidth(s) > W;
        return (
          <g key={r.label}>
            <T x={0} y={at[i] + 10} size={13} weight={600} fill={t.ink}>{r.label}</T>
            <rect x={0} y={b} width={W - 50} height={bh} rx="4" fill={t.track} />
            <path d={barPath(0, X(r.value * c.grow), b, bh)} fill={t.series[0]} />
            <T x={W} y={b + bh / 2} anchor="end" size={14} weight={700} fill={t.ink} o={c.reveal}>{pc(r.value)}</T>
            {r.marker && <g><line x1={x} x2={x} y1={b - 5} y2={b + bh + 7} stroke={t.surface} strokeWidth="4" /><line x1={x} x2={x} y1={b - 5} y2={b + bh + 7} stroke={t.ink} strokeWidth="1.5" strokeDasharray="4 3" />
              <T x={x + (left ? -6 : 6)} anchor={left ? "end" : "start"} y={b + bh + 12} fill={t.ink2}>{s}</T></g>}
          </g>
        );
      })}
    </Frame>
  );
}
