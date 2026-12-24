import Frame, { NoChart, T, type Mark } from "./Frame";
import { barPath, fitName, fitText } from "./geometry";
import { GROUP_ORDER, ordinal, useChart, type ChartProps } from "./shared";

/** l and r are percentiles (null = not recorded); lv and rv the raw per-90 values. */
export interface ButterflyRow { label: string; group?: string; l: number | null; r: number | null; lv?: number | null; rv?: number | null; key?: string }
interface Props extends ChartProps { left: string; right: string; rows: ButterflyRow[]; basis?: string; onPick?: (key: string) => void }
/** Two players' percentile bars face each other. Rows sort by difference inside each group. */
export default function Butterfly({ left, right, rows, basis, onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  if (!rows.length) return <NoChart>No shared stats to compare.</NoChart>;
  const phone = W < 480, mid = phone ? 6 : 140, rowH = phone ? 40 : 26, tip = 32, half = (W - mid) / 2 - tip;
  const rank = (g: string) => GROUP_ORDER.indexOf(g) + 1 || 99, groups = [...new Set(rows.map((r) => r.group ?? ""))].sort((a, b) => rank(a) - rank(b));
  const diff = (r: ButterflyRow) => (r.l === null || r.r === null ? -999 : r.l - r.r);
  let y = 40;
  const items: ({ head: string; y: number } | { row: ButterflyRow; y: number })[] = [];
  for (const g of groups) {
    if (g) { items.push({ head: g, y: y + 14 }); y += 28; }
    for (const row of rows.filter((r) => (r.group ?? "") === g).sort((a, b) => diff(b) - diff(a))) { items.push({ row, y }); y += rowH; }
    y += 6;
  }
  const H = y + (basis ? 20 : 0), bars = items.filter((i) => "row" in i);
  const val = (p: number | null, v?: number | null) => (p === null ? "not recorded" : `${ordinal(p)}${v != null ? ` (${v.toFixed(2)} per 90)` : ""}`);
  const marks: Mark[] = bars.map(({ row, y: ry }) => ({ x: tip, y: ry, w: W - 2 * tip, h: rowH, pick: row.key,
    tip: { title: row.label, lines: [{ label: left, value: val(row.l, row.lv), color: t.series[0] }, { label: right, value: val(row.r, row.rv), color: t.series[1] }] } }));
  const lead = (a: number | null, b: number | null) => bars.filter(({ row }) => (a === 1 ? row.l !== null && row.r !== null && row.l > row.r : b === 1 && row.l !== null && row.r !== null && row.r > row.l)).length;
  const xl = W / 2 - mid / 2, xr = W / 2 + mid / 2;
  return (
    <Frame c={c} H={H} marks={marks} onPick={onPick} label={`${left} against ${right}, percentiles${basis ? ` among ${basis}` : ""}. ${left} leads on ${lead(1, null)}, ${right} on ${lead(null, 1)} of ${bars.length}.`}>
      {(on) => (
        <>
          <rect x={0} y={5} width="12" height="12" rx="3" fill={t.series[0]} /><T x={18} y={11} size={15} weight={700} fill={t.ink}>{fitName(left, W / 2 - 34, 15, 700)}</T>
          <rect x={W - 12} y={5} width="12" height="12" rx="3" fill={t.series[1]} /><T x={W - 18} y={11} size={15} weight={700} anchor="end" fill={t.ink}>{fitName(right, W / 2 - 34, 15, 700)}</T>
          {items.map((it) => {
            if ("head" in it) return <T key={`g${it.head}`} x={W / 2} y={it.y} anchor="middle" weight={700} fill={t.ink2}>{it.head}</T>;
            const { row, y: ry } = it, i = bars.findIndex((b) => b.row === row), by = ry + (phone ? 20 : 6), cy = by + 7;
            const side = (p: number | null, other: number | null, dir: -1 | 1, k: number) => {
              const x0 = dir < 0 ? xl : xr, x1 = x0 + dir * (half * ((p ?? 0) / 100) * c.grow);
              return (
                <g>
                  <path d={barPath(x0, x0 + dir * half, by, 14)} fill={t.track} />
                  {p !== null && <path d={barPath(x0, x1 + dir * 2, by, 14)} fill={t.series[k]} fillOpacity={other !== null && p < other ? 0.45 : 1} />}
                  <T x={(p === null ? x0 : x1 + dir * 2) + dir * 7} y={cy} anchor={dir < 0 ? "end" : "start"} size={12} weight={other === null || (p ?? -1) >= other ? 700 : 500} fill={t.ink}>{p === null ? "–" : Math.round(p)}</T>
                </g>
              );
            };
            return (
              <g key={row.label}>
                {on === i && <rect x={0} y={ry} width={W} height={rowH} rx="6" fill={t.soft} fillOpacity="0.4" />}
                {side(row.l, row.r, -1, 0)}{side(row.r, row.l, 1, 1)}
                <T x={W / 2} y={phone ? ry + 10 : cy} anchor="middle" weight={500} size={phone ? 12 : 13} fill={t.ink}>{fitText(row.label, phone ? W - 20 : mid - 8, phone ? 12 : 13, 500)}</T>
              </g>
            );
          })}
          {basis && <T x={W / 2} y={H - 9} anchor="middle" fill={t.ink2}>{`Percentile among ${basis}`}</T>}
        </>
      )}
    </Frame>
  );
}
