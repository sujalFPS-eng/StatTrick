import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { axis, eurTick, Grid, signedEur, type Format } from "./axes";
import { lower, fitName, fitText, textWidth } from "./geometry";
import { useChart, type ChartProps } from "./shared";

export interface DumbbellRow { name: string; sub?: string | null; a: number; b: number; low?: number | null; high?: number | null }
interface Props extends ChartProps {
  rows: DumbbellRow[]; aLabel: string; bLabel: string; rangeLabel?: string;
  /** Draw b as an arrowhead: a change over time rather than two readings. */
  arrow?: boolean;
  format?: Format; delta?: (r: DumbbellRow) => string; onPick?: (name: string) => void;
}
/** Two values per row and the gap between them: blue when b is higher, orange when lower. */
export default function Dumbbell({ rows, aLabel, bLabel, rangeLabel = "Fair range", arrow, format = eurTick, delta = (r) => signedEur(r.b - r.a), onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  if (!rows.length) return <NoChart>Nothing to compare yet.</NoChart>;
  const phone = W < 480, hasRange = rows.some((r) => r.low != null && r.high != null);
  const all = rows.flatMap((r) => [r.a, r.b, ...(r.low != null && r.high != null ? [r.low, r.high] : [])]);
  const lo = Math.min(...all), hi = Math.max(...all);
  const ax = axis(all, phone ? 3 : 5, { zero: true, log: lo > 0 && hi / lo > 20 });
  const L = phone ? 14 : Math.min(210, Math.max(...rows.map((r) => Math.max(textWidth(r.name, 13, 600), textWidth(r.sub ?? "", 11)))) + 18);
  const R = Math.max(...rows.map((r) => textWidth(delta(r), 13, 700))) + 18;
  const X = ax.scale(L, W - R), rowH = phone ? 50 : 34;
  const lg = legend([{ label: aLabel, color: t.ink, shape: "ring" }, { label: `${bLabel}, higher`, color: t.under, shape: "dot" }, { label: `${bLabel}, lower`, color: t.over, shape: "dot" },
    ...(hasRange ? [{ label: rangeLabel, color: t.soft, shape: "bar" as const }] : [])].filter((l) => !(l.label.endsWith(", higher") && !rows.some((r) => r.b >= r.a)) && !(l.label.endsWith(", lower") && !rows.some((r) => r.b < r.a))) as Parameters<typeof legend>[0], W, t.ink2);
  const y0 = lg.h, y1 = y0 + rows.length * rowH + 4;
  const cy = (i: number) => y0 + i * rowH + (phone ? 34 : rowH / 2);
  const marks: Mark[] = rows.map((r, i) => ({ x: 0, y: y0 + i * rowH, w: W, h: rowH, pick: r.name, tip: { title: r.name, note: r.sub ?? undefined, lines: [
    { label: aLabel, value: format(r.a) }, { label: bLabel, value: format(r.b) }, ...(r.low != null && r.high != null ? [{ label: lower(rangeLabel), value: `${format(r.low)} – ${format(r.high)}` }] : [])] } }));
  return (
    <Frame c={c} H={y1 + (ax.log ? 42 : 24)} marks={marks} onPick={onPick} label={`${aLabel} against ${bLabel}: ${rows.slice(0, 10).map((r) => `${r.name} ${format(r.a)} to ${format(r.b)}`).join(", ")}`}>
      {(on) => (
        <>
          {lg.node}
          <Grid t={t} x={ax} X={X} Y={() => 0} fx={format} box={{ l: L, r: W - R, t: y0, b: y1 }} xLabel={ax.log ? "Price" : undefined} />
          {rows.map((r, i) => {
            const y = cy(i), a = X(r.a), b = a + (X(r.b) - a) * c.grow, col = r.b >= r.a ? t.under : t.over, dir = Math.sign(b - a) || 1;
            return (
              <g key={r.name}>
                {on === i && <rect x={0} y={y0 + i * rowH} width={W} height={rowH} rx="6" fill={t.soft} fillOpacity="0.4" />}
                {phone
                  ? <T x={L} y={y - 21} size={13} weight={600} fill={t.ink} halo={t.surface}>{fitText(r.sub ? `${r.name} · ${r.sub}` : r.name, W - 20, 13, 600)}</T>
                  : <g><T x={0} y={y - (r.sub ? 7 : 0)} size={13} weight={600} fill={t.ink}>{fitName(r.name, L - 14, 13, 600)}</T>{r.sub && <T x={0} y={y + 8} size={11} fill={t.ink2}>{fitText(r.sub, L - 14, 11)}</T>}</g>}
                {r.low != null && r.high != null && <rect x={X(r.low)} y={y - 4} width={Math.max(2, X(r.high) - X(r.low))} height="8" rx="4" fill={t.soft} />}
                <line x1={a} x2={b} y1={y} y2={y} stroke={col} strokeWidth="3" />
                {arrow
                  ? <path d={`M${b + dir * 5},${y}l${-dir * 11},-6.5v13z`} fill={col} stroke={t.surface} strokeWidth="1.5" strokeLinejoin="round" />
                  : <circle cx={b} cy={y} r={on === i ? 8 : 6} fill={col} stroke={t.surface} strokeWidth="2" />}
                <circle cx={a} cy={y} r="5" fill={t.surface} stroke={t.ink} strokeWidth="2" />
                <T x={W} y={y} anchor="end" size={13} weight={700} fill={t.ink}>{delta(r)}</T>
              </g>
            );
          })}
        </>
      )}
    </Frame>
  );
}
