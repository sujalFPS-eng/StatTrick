import Frame, { T, type Mark } from "./Frame";
import { barPath, surname } from "./geometry";
import { fitRows, useChart, type ChartProps } from "./shared";

interface Props extends ChartProps {
  stats: { key: string; label: string }[]; rows: { player: string; values: Record<string, number | null> }[]; mode: "value" | "percentile";
  format?: (stat: string, v: number) => string;
}
/** One small panel per stat, one bar per player; each stat keeps its own scale. */
export default function StatBars({ stats: all, rows, mode, format, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c, pct = mode === "percentile", narrow = W < 600, gap = 5, L = narrow ? 96 : 170, R = narrow ? 48 : 70, head = c.fixed ? 22 : 26, tail = c.fixed ? 8 : 14;
  const fit = fitRows(c, all.length, head + tail + rows.length * ((c.fixed ? 17 : 22) + gap), 0, head + tail + rows.length * 44), panel = fit.rowH, rowH = (panel - head - tail) / rows.length - gap, stats = all.slice(0, fit.n);
  const fmt = (k: string, v: number) => (pct ? `${Math.round(v)}` : format ? format(k, v) : Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(2));
  const bars = stats.flatMap((s, si) => rows.map((r, k) => ({ s, r, k, v: r.values[s.key] ?? null, y: si * panel + head + k * (rowH + gap) })));
  const marks: Mark[] = bars.map((b) => ({ x: 0, y: b.y, w: W, h: rowH, tip: { title: b.r.player, note: b.v === null ? "Not recorded" : undefined, lines: b.v === null ? undefined : [{ label: pct ? `score out of 100, ${b.s.label}` : b.s.label, value: pct ? String(Math.round(b.v)) : fmt(b.s.key, b.v), color: t.series[b.k] }] } }));
  return (
    <Frame c={c} H={stats.length * panel + (fit.note ? 20 : 0)} marks={marks} label={`${pct ? "Scores out of 100" : "Values"} for ${rows.map((r) => r.player).join(", ")}: ${stats.map((s) => s.label).join(", ")}`}>
      {(on) => <>{stats.map((s, si) => {
        const y0 = si * panel, max = pct ? 100 : Math.max(1e-9, ...rows.map((r) => Math.abs(r.values[s.key] ?? 0))) * 1.05, X = (v: number) => L + (Math.max(0, v) / max) * (W - L - R);
        return (
          <g key={s.key}>
            <T x={0} y={y0 + 12} size={14} weight={700} fill={t.ink}>{s.label}</T>
            {bars.filter((b) => b.s === s).map((b) => (
              <g key={b.r.player}>
                <T x={L - 10} y={b.y + rowH / 2} size={13} weight={on !== null && bars[on] === b ? 700 : 400} anchor="end" fill={t.ink2}>{narrow ? surname(b.r.player) : b.r.player}</T>
                <rect x={L} y={b.y} width={W - L - R} height={rowH} rx="4" fill={t.track} />
                {b.v !== null && <path d={barPath(L, Math.max(L + 3, X(b.v * c.grow)), b.y, rowH)} fill={t.series[b.k]} />}
                <T x={b.v !== null ? X(b.v * c.grow) + 8 : L + 8} y={b.y + rowH / 2} size={13} weight={600} fill={t.ink} halo={b.v !== null && X(b.v) < W - R - 40 ? t.track : undefined} o={b.v === null ? 1 : c.reveal}>{b.v !== null ? fmt(s.key, b.v) : "not recorded"}</T>
              </g>
            ))}
            {pct && <g><line x1={X(50)} x2={X(50)} y1={y0 + head - 4} y2={y0 + panel - tail} stroke={t.ink2} strokeWidth="1.5" strokeDasharray="6 4" /><T x={X(50)} y={y0 + 13} anchor="middle" fill={t.ink2}>{si === 0 || !narrow ? "Middle" : ""}</T></g>}
          </g>
        );
      })}{fit.note && <T x={0} y={stats.length * panel + 10} fill={t.ink2}>{`${fit.note} stats`}</T>}</>}
    </Frame>
  );
}
