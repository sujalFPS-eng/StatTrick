import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { eurTick, type Format } from "./axes";
import { fitText, lower, squarify, surname, textWidth } from "./geometry";
import { DARK_TEXT, useChart, type ChartProps, roomy } from "./shared";

/** tone: 1 priced below the fair range (blue), -1 above it (orange), 0 inside (grey). */
export interface TreemapItem { name: string; group: string; value: number; tone: -1 | 0 | 1; sub?: string }
interface Props extends ChartProps { items: TreemapItem[]; format?: Format; toneLabels?: [string, string, string]; onPick?: (name: string) => void }
const sum = (xs: TreemapItem[]) => xs.reduce((a, b) => a + b.value, 0);
/** Who holds the squad's value: area = price, in blocks per unit. Names too long for their box become a number with a key below. */
export default function Treemap({ items, format = eurTick, toneLabels = ["Priced above fair range", "Fair", "Priced below fair range"], onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  const good = items.filter((i) => i.value > 0);
  if (!good.length) return <NoChart>No prices recorded.</NoChart>;
  const fill = { [-1]: t.overTint, 0: t.neutral, 1: t.underTint } as Record<number, string>;
  const lg = legend(([-1, 0, 1] as const).filter((k) => good.some((i) => i.tone === k)).map((k) => ({ label: toneLabels[k + 1], color: fill[k] })), W, t.ink2);
  const plot = (c.H ?? (W < 560 ? 320 : roomy(W, 400)) + lg.h) - lg.h, total = sum(good);
  const groups = [...new Set(good.map((i) => i.group))].map((g) => ({ gs: [g], items: good.filter((i) => i.group === g).sort((a, b) => b.value - a.value) })).sort((a, b) => sum(b.items) - sum(a.items));
  // a unit too small for a heading of its own (one keeper) joins the smallest other unit, and that heading names both
  while (groups.length > 1 && sum(groups[groups.length - 1].items) < 0.07 * total) {
    const s = groups.pop()!, to = groups[groups.length - 1];
    to.gs.push(...s.gs); to.items.push(...s.items);
  }
  const heading = (g: (typeof groups)[number], room: number) => {
    const parts = g.gs.map((x) => [x, format(sum(g.items.filter((i) => i.group === x)))]), long = parts.map(([x, v], i) => `${i ? lower(x) : x} ${v}`).join(", ");
    return textWidth(long, 13, 700) <= room ? long : fitText(parts.map(([x, v]) => `${({ Goalkeeping: "GK", Defence: "Def", Midfield: "Mid", Attack: "Att" } as Record<string, string>)[x] ?? x} ${v}`).join(", "), room, 13, 700);
  };
  const layout = (h: number, wide: number) => {
    // narrow drawings stack the units, and boxes may come out wider than tall, as names are
    let at = lg.h;
    const outer = W < 480 ? groups.map((g) => { const o = { x: 0, y: at, w: W, h: (h * sum(g.items)) / total }; at += o.h; return o; }) : squarify(groups.map((g) => sum(g.items)), { x: 0, y: lg.h, w: W, h });
    const cells = groups.flatMap(({ items: its }, gi) => {
      const o = outer[gi], head = o.h > 46 && o.w > 50 ? 22 : 0;
      return squarify(its.map((i) => i.value), { x: 0, y: o.y + head, w: (o.w - 4) / wide, h: o.h - head - 4 }).map((b, k) => ({ it: its[k], b: { ...b, x: o.x + 2 + b.x * wide, w: b.w * wide } }));
    });
    let n = 0;
    const drawn = cells.map(({ it, b }) => {
      const w = Math.max(0, b.w - 2), bh = Math.max(0, b.h - 2), price = format(it.value), last = surname(it.name);
      const [nm, s] = ([[it.name, 13], [last, 13], [last, 12], [last, 11]] as [string, number][]).find(([x, z]) => textWidth(x, z, 600) <= w - 11 && bh >= 18) ?? [null, 12];
      return { it, b, w, h: bh, price, nm, s, key: nm ? 0 : ++n };
    });
    const keyed = drawn.filter((d) => d.key).map((d) => `${d.key} ${surname(d.it.name)} ${d.price}`), lines: string[] = [];
    for (const k of keyed) { const l = lines[lines.length - 1]; if (l !== undefined && textWidth(`${l}, ${k}`) <= W) lines[lines.length - 1] = `${l}, ${k}`; else lines.push(k); }
    return { outer, drawn, lines };
  };
  // the shape that leaves the fewest names out of their boxes
  const best = (h: number) => [1, 1.4, 1.9, 2.6, 3.4].map((k) => layout(h, k)).reduce((a, b) => (b.lines.join().length < a.lines.join().length ? b : a));
  const first = best(plot), room = first.lines.length * 18 + (first.lines.length ? 6 : 0), { outer, drawn, lines } = c.H && room ? best(plot - room) : first;       // an export gives the key room from the plot
  const y1 = Math.max(...outer.map((o) => o.y + o.h)), H = y1 + (lines.length ? lines.length * 18 + 6 : 0);
  const marks: Mark[] = drawn.map(({ it, b }) => ({ x: b.x, y: b.y, w: b.w, h: b.h, pick: it.name, tip: { title: it.name, note: it.sub ?? toneLabels[it.tone + 1],
    lines: [{ label: lower(it.group), value: format(it.value) }, { label: "of the squad's value", value: `${Math.round((it.value / total) * 100)}%` }] } }));
  return (
    <Frame c={c} H={H} marks={marks} onPick={onPick} label={`Squad value ${format(total)}: ${groups.map((g) => heading(g, 999)).join(", ")}. Largest: ${[...good].sort((a, b) => b.value - a.value).slice(0, 3).map((i) => i.name).join(", ")}.`}>
      {(on) => (
        <>
          {lg.node}
          {groups.map((g, gi) => { const o = outer[gi]; return o.h > 46 && o.w > 50 && <T key={g.gs[0]} x={o.x + 4} y={o.y + 11} size={13} weight={700} fill={t.ink}>{heading(g, o.w - 6)}</T>; })}
          {drawn.map(({ it, b, w, h, price, nm, s, key }, i) => (
            <g key={it.name} opacity={c.grow}>
              <rect x={b.x + 1} y={b.y + 1} width={w} height={h} rx={Math.min(6, w / 3, h / 3)} fill={fill[it.tone]} stroke={on === i ? t.ink : "none"} strokeWidth="2" />
              {nm ? <T x={b.x + 7} y={b.y + 1 + Math.min(h / 2, 15)} size={s} weight={600} fill={DARK_TEXT}>{nm}</T> : <T x={b.x + 1 + w / 2} y={b.y + 1 + h / 2} anchor="middle" weight={700} fill={DARK_TEXT}>{key}</T>}
              {nm && h >= 40 && textWidth(price, 12) <= w - 12 && <T x={b.x + 8} y={b.y + 32} fill={DARK_TEXT}>{price}</T>}
            </g>
          ))}
          {lines.map((l, i) => <T key={l} x={2} y={y1 + 16 + i * 18} fill={t.ink2}>{l}</T>)}
        </>
      )}
    </Frame>
  );
}
