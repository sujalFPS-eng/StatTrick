import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { eurTick, type Format } from "./axes";
import { fitText, squarify, surname, textWidth } from "./geometry";
import { DARK_TEXT, useChart, type ChartProps } from "./shared";

/** tone: 1 priced below the fair range (blue), -1 above it (orange), 0 inside (grey). */
export interface TreemapItem { name: string; group: string; value: number; tone: -1 | 0 | 1; sub?: string }
interface Props extends ChartProps { items: TreemapItem[]; format?: Format; toneLabels?: [string, string, string]; onPick?: (name: string) => void }
/** Who holds the squad's value: area = price, in blocks per unit. */
export default function Treemap({ items, format = eurTick, toneLabels = ["Priced above fair range", "Fair", "Priced below fair range"], onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  const good = items.filter((i) => i.value > 0);
  if (!good.length) return <NoChart>No prices recorded.</NoChart>;
  const fill = { [-1]: t.overTint, 0: t.neutral, 1: t.underTint } as Record<number, string>;
  const lg = legend(([-1, 0, 1] as const).filter((k) => good.some((i) => i.tone === k)).map((k) => ({ label: toneLabels[k + 1], color: fill[k] })), W, t.ink2);
  const H = (c.H ?? (W < 560 ? 320 : 400)) + (c.H ? 0 : lg.h), sum = (xs: TreemapItem[]) => xs.reduce((a, b) => a + b.value, 0);
  const total = sum(good), groups = [...new Set(good.map((i) => i.group))].map((g) => ({ g, items: good.filter((i) => i.group === g).sort((a, b) => b.value - a.value) })).sort((a, b) => sum(b.items) - sum(a.items));
  const outer = squarify(groups.map((g) => sum(g.items)), { x: 0, y: lg.h, w: W, h: H - lg.h });
  const cells = groups.flatMap(({ g, items: its }, gi) => {
    const o = outer[gi], head = o.h > 46 && o.w > 50 ? 22 : 0;                       // a sliver keeps its cells and drops its heading
    return squarify(its.map((i) => i.value), { x: o.x + 2, y: o.y + head, w: o.w - 4, h: o.h - head - 4 }).map((b, k) => ({ it: its[k], g, b }));
  });
  const marks: Mark[] = cells.map(({ it, g, b }) => ({ x: b.x, y: b.y, w: b.w, h: b.h, pick: it.name, tip: { title: it.name, note: it.sub ?? toneLabels[it.tone + 1],
    lines: [{ label: g.toLowerCase(), value: format(it.value) }, { label: "of the squad's value", value: `${Math.round((it.value / total) * 100)}%` }] } }));
  return (
    <Frame c={c} H={H} marks={marks} onPick={onPick} label={`Squad value ${format(total)}: ${groups.map((g) => `${g.g} ${format(sum(g.items))}`).join(", ")}. Largest: ${[...good].sort((a, b) => b.value - a.value).slice(0, 3).map((i) => i.name).join(", ")}.`}>
      {(on) => (
        <>
          {lg.node}
          {groups.map(({ g, items: its }, gi) => { const o = outer[gi]; return o.h > 46 && o.w > 50 && <T key={g} x={o.x + 4} y={o.y + 11} size={13} weight={700} fill={t.ink}>{fitText(`${g} ${format(sum(its))}`, o.w - 8, 13, 700)}</T>; })}
          {cells.map(({ it, b }, i) => {
            const w = Math.max(0, b.w - 2), h = Math.max(0, b.h - 2), price = format(it.value);
            const nm = textWidth(it.name, 13, 600) <= w - 16 ? it.name : surname(it.name);
            const fits = textWidth(nm, 13, 600) <= w - 16 && textWidth(price) <= w - 16 && h >= 44;
            const small = fits || h < 20 || w < 38 ? 0 : textWidth(nm, 12, 600) <= w - 12 ? 12 : 11;      // name alone, cut short in a narrow cell
            return (
              <g key={it.name} opacity={c.grow}>
                <rect x={b.x + 1} y={b.y + 1} width={w} height={h} rx={Math.min(6, w / 3, h / 3)} fill={fill[it.tone]} stroke={on === i ? t.ink : "none"} strokeWidth="2" />
                {fits && <><T x={b.x + 9} y={b.y + 16} size={13} weight={600} fill={DARK_TEXT}>{nm}</T><T x={b.x + 9} y={b.y + 33} fill={DARK_TEXT}>{price}</T></>}
                {small > 0 && <T x={b.x + 7} y={b.y + 1 + Math.min(h / 2, 15)} size={small} weight={600} fill={DARK_TEXT}>{fitText(nm, w - 10, small, 600)}</T>}
                {small > 0 && h >= 44 && textWidth(price, small) <= w - 10 && <T x={b.x + 7} y={b.y + 32} size={small} fill={DARK_TEXT}>{price}</T>}
              </g>
            );
          })}
        </>
      )}
    </Frame>
  );
}
