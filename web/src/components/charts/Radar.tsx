import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { polar, textWidth, wrapText } from "./geometry";
import { useChart, type ChartProps } from "./shared";

/** Percentiles 0 to 100 for up to 4 players. */
export default function Radar({ axes, series, ...size }: { axes: string[]; series: { name: string; values: number[] }[] } & ChartProps) {
  const c = useChart(size), { W, theme: t } = c, n = axes.length;
  if (n < 3) return <NoChart>Too few shared stats to draw a radar.</NoChart>;
  const ang = (i: number) => -Math.PI / 2 + (2 * Math.PI * i) / n, labels = axes.map((a) => wrapText(a, W < 420 ? 76 : 110));
  const lg = legend(series.length > 1 ? series.map((s, k) => ({ label: s.name, color: t.series[k] })) : [], W, t.ink2);
  const R = Math.min(150, c.H ? Math.max(60, (c.H - lg.h - 68) / 2) : 150, ...labels.map((l, i) => { const cos = Math.abs(Math.cos(ang(i))); return cos < 0.12 ? 150 : (W / 2 - Math.max(...l.map((x) => textWidth(x))) - 2) / cos - 14; }));
  const cx = W / 2, cy = lg.h + R + 34, pt = (i: number, v: number) => polar(cx, cy, (R * v) / 100, ang(i));
  const marks: Mark[] = axes.map((a, i) => { const [x, y] = pt(i, Math.max(...series.map((s) => s.values[i] ?? 0))); return { x, y: y - 5, tip: { title: a, lines: series.map((s, k) => ({ label: series.length > 1 ? s.name : "out of 100", value: String(Math.round(s.values[i] ?? 0)), color: series.length > 1 ? t.series[k] : undefined })) } }; });
  return (
    <Frame c={c} H={cy + R + 34} marks={marks} label={`Scores out of 100: ${series.map((s) => `${s.name}, ${axes.map((a, i) => `${a} ${s.values[i]}`).join(", ")}`).join("; ")}`}>
      {(on) => (
        <>
          {lg.node}
          {[25, 50, 75, 100].map((g) => <polygon key={g} points={axes.map((_, i) => pt(i, g).join(",")).join(" ")} fill="none" stroke={t.grid} />)}
          {axes.map((a, i) => {
            const [x, y] = pt(i, 100), [lx, ly] = polar(cx, cy, R + 14, ang(i)), cos = Math.cos(ang(i)), l = labels[i];
            return <g key={a}><line x1={cx} y1={cy} x2={x} y2={y} stroke={t.grid} />{l.map((w, k) => <T key={k} x={lx} y={ly + (k - (l.length - 1) / 2) * 14} anchor={Math.abs(cos) < 0.12 ? "middle" : cos > 0 ? "start" : "end"} weight={on === i ? 700 : 500} fill={t.ink}>{w}</T>)}</g>;
          })}
          {series.map((s, k) => (
            <g key={s.name}>
              <polygon points={s.values.map((v, i) => pt(i, v * c.grow).join(",")).join(" ")} fill={t.series[k]} fillOpacity="0.12" stroke={t.series[k]} strokeWidth="2" strokeLinejoin="round" />
              {s.values.map((v, i) => { const [x, y] = pt(i, v * c.grow); return <circle key={i} cx={x} cy={y} r={on === i ? 6 : 4} fill={t.series[k]} stroke={t.surface} strokeWidth="2" />; })}
            </g>
          ))}
        </>
      )}
    </Frame>
  );
}
