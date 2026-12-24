import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { fitName, fitText, linear, textWidth } from "./geometry";
import { fitRows, useChart, type ChartProps, type ChartTheme } from "./shared";

/** points: how much of the total this part adds (they sum to `total`). `label` goes in the legend, so put the weight in it. */
export interface RacePart { key: string; label: string; points: number }
export interface RaceStackRow { name: string; club?: string; parts: RacePart[]; total: number; pick?: string }
interface Props extends ChartProps { rows: RaceStackRow[]; max?: number; totalLabel?: string; onPick?: (id: string) => void }

/** Series colours for the first five parts, then these: eight parts, ten in a season with a World Cup, and no two may look alike. */
const MORE = ["#C2357A", "#947000"], LAST = "#8A5A3C";
const partColor = (i: number, t: ChartTheme) => t.series[i] ?? [...MORE, t.axis, LAST, t.context][(i - t.series.length) % 5];

/** What each total is made of: one stacked bar per player. Any number of parts, in the order first seen. */
export default function RaceStack({ rows: all, max = 100, totalLabel = "Race Score", onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  if (!all.length) return <NoChart>The race table isn't built yet.</NoChart>;
  const phone = W < 480, keys = [...new Map(all.flatMap((r) => r.parts).map((p) => [p.key, p.label]))];
  const lg = legend(keys.map(([, label], i) => ({ label, color: partColor(i, t) })), W, t.ink2);
  const fit = fitRows(c, all.length, c.fixed && phone ? 40 : phone ? 46 : 36, lg.h + 22, 60), rowH = fit.rowH, bh = Math.max(20, Math.min(30, rowH - 20)), rows = all.slice(0, fit.n);
  const L = phone ? 0 : Math.min(220, Math.max(...rows.map((r) => Math.max(textWidth(r.name, 13, 600), textWidth(r.club ?? "", 11)))) + 42);
  const X = linear(0, max, L, W - 48), y1 = lg.h + rows.length * rowH;
  const marks: Mark[] = rows.map((r, i) => ({ x: 0, y: lg.h + i * rowH, w: W, h: rowH, pick: r.pick, tip: { title: r.name, note: r.club, lines: [{ label: totalLabel, value: r.total.toFixed(1) },
    ...r.parts.map((p) => ({ label: p.label, value: p.points.toFixed(1), color: partColor(keys.findIndex(([k]) => k === p.key), t) }))] } }));
  return (
    <Frame c={c} H={y1 + (fit.note ? 42 : 22)} marks={marks} onPick={onPick} label={`${totalLabel}: ${rows.map((r) => `${r.name} ${r.total.toFixed(1)}`).join(", ")}`}>
      {(on) => (
        <>
          {lg.node}
          {[0, 25, 50, 75, 100].map((f) => { const v = (f * max) / 100; return <g key={f}><line x1={X(v)} x2={X(v)} y1={lg.h} y2={y1} stroke={t.grid} /><T x={X(v)} y={y1 + 12} anchor={f === 0 && phone ? "start" : "middle"} fill={t.ink2}>{v}</T></g>; })}
          {rows.map((r, i) => {
            const top = lg.h + i * rowH, y = top + (phone ? 19 : (rowH - bh) / 2);
            let at = 0;
            return (
              <g key={r.name}>
                {on === i && <rect x={0} y={top} width={W} height={rowH} rx="6" fill={t.soft} fillOpacity="0.4" />}
                {phone ? <T x={0} y={top + 11} size={13} weight={600} fill={t.ink} halo={t.surface}>{fitText(`${i + 1}  ${r.name}${r.club ? ` · ${r.club}` : ""}`, W, 13, 600)}</T> : (
                  <g><T x={16} y={y + bh / 2} anchor="end" size={13} fill={t.ink2}>{i + 1}</T><T x={26} y={y + bh / 2 - (r.club ? 7 : 0)} size={13} weight={600} fill={t.ink}>{fitName(r.name, L - 36, 13, 600)}</T>
                    {r.club && <T x={26} y={y + bh / 2 + 8} size={11} fill={t.ink2}>{fitText(r.club, L - 36, 11)}</T>}</g>
                )}
                {keys.map(([k], j) => {
                  const v = r.parts.find((p) => p.key === k)?.points ?? 0, x0 = X(at * c.grow), x1 = X((at + v) * c.grow);
                  at += v;
                  const w = x1 - x0 - 2;                                           // 2px gap between segments
                  if (w <= 0) return null;
                  const lab = v.toFixed(v >= 10 ? 0 : 1);
                  return <g key={k}><rect x={x0} y={y} width={w} height={bh} rx="3" fill={partColor(j, t)} />{w >= 32 && <T x={x0 + w / 2} y={y + bh / 2} anchor="middle" weight={600} fill="#FFFFFF" o={c.reveal}>{lab}</T>}</g>;
                })}
                <T x={X(r.total * c.grow) + 6} y={y + bh / 2} size={14} weight={700} fill={t.ink} halo={t.surface} o={c.reveal}>{r.total.toFixed(1)}</T>
              </g>
            );
          })}
          {fit.note && <T x={0} y={y1 + 32} fill={t.ink2}>{`The top ${rows.length}`}</T>}
        </>
      )}
    </Frame>
  );
}
