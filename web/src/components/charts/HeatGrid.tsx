import Frame, { legend, T, type LegendItem, type Mark } from "./Frame";
import { fitText, textWidth, wrapText } from "./geometry";
import { divergingFill, percentileFill, useChart, type ChartProps } from "./shared";

export interface HeatHead { key: string; label: string; /** Used where the label is too wide for its column. */ short?: string }
interface Props extends ChartProps {
  rows: HeatHead[]; cols: HeatHead[];
  /** null = recorded as blank or not judged: an empty cell with a dot. */
  value: (row: string, col: string) => number | null;
  /** diverging: SDs around a target of 0. sequential: percentiles. */
  scale: "diverging" | "sequential";
  format?: (v: number) => string; tipLine?: (row: string, col: string) => { label: string; value: string }[]; missing?: string;
  selected?: string | null; onPick?: (row: string, col: string) => void;
}
const signed = (v: number) => { const a = Math.abs(v).toFixed(1); return a === "0.0" ? "0" : `${v > 0 ? "+" : "−"}${a}`; };
/** Rows by columns, coloured, with the number in each cell. Turns itself on its side when the columns don't fit. */
export default function HeatGrid({ rows, cols, value, scale, format = (v) => (scale === "diverging" ? signed(v) : `${Math.round(v)}`), tipLine, missing = "Not judged", selected, onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  const headW = (hs: HeatHead[]) => Math.min(W * 0.36, Math.max(...hs.map((r) => textWidth(r.label, 13, 600))) + 14);
  const flip = (W - headW(rows)) / cols.length < 58;
  const R = flip ? cols : rows, C = flip ? rows : cols, L = headW(R), cw = Math.min(110, (W - L) / C.length), ch = 42;
  const items: LegendItem[] = scale === "diverging"
    ? [{ label: "Below target", color: t.over }, { label: "On target", color: t.neutral }, { label: "Above target", color: t.under }]
    : [{ label: "Under 40th percentile", color: percentileFill(0, t).fill }, { label: "60th", color: percentileFill(60, t).fill }, { label: "95th and up", color: percentileFill(99, t).fill }];
  const lg = legend(items, W, t.ink2), heads = C.map((x) => wrapText(x.short && x.label.split(" ").some((w) => textWidth(w, 12, 600) > cw - 6) ? x.short : x.label, cw - 6, 12, 600)), y0 = lg.h + Math.max(...heads.map((x) => x.length)) * 15 + 8;
  const cells = R.flatMap((r, i) => C.map((k, j) => ({ row: flip ? k : r, col: flip ? r : k, v: value(flip ? k.key : r.key, flip ? r.key : k.key), x: L + j * cw, y: y0 + i * ch })));
  const marks: Mark[] = cells.map((q) => ({ x: q.x, y: q.y, w: cw, h: ch, pick: `${q.row.key}\n${q.col.key}`, tip: { title: `${q.row.label}: ${q.col.label}`, note: q.v === null ? missing : undefined, lines: q.v === null ? [] : tipLine?.(q.row.key, q.col.key) ?? [{ label: scale === "diverging" ? "standard deviations against target" : "percentile", value: format(q.v) }] } }));
  return (
    <Frame c={c} H={y0 + R.length * ch + 2} marks={marks} onPick={onPick && ((id) => { const [r, k] = id.split("\n"); onPick(r, k); })} label={`Grid of ${rows.map((r) => r.label).join(", ")} by ${cols.map((x) => x.label).join(", ")}`}>
      {(on) => (
        <>
          {lg.node}
          {heads.map((ls, j) => ls.map((l, k) => <T key={`${j}${k}`} x={L + j * cw + cw / 2} y={y0 - 12 - (ls.length - 1 - k) * 15} anchor="middle" weight={600} fill={t.ink2}>{l}</T>))}
          {R.map((r, i) => <T key={r.key} x={0} y={y0 + i * ch + ch / 2} size={13} weight={selected === r.key ? 700 : 600} fill={t.ink}>{fitText(r.label, L - 8, 13, 600)}</T>)}
          {cells.map((q, i) => {
            const f = q.v === null ? null : (scale === "diverging" ? divergingFill : percentileFill)(q.v, t), sel = selected === q.row.key;
            return (
              <g key={i} opacity={selected && !sel ? 0.55 : 1}>
                <rect x={q.x + 1} y={q.y + 1} width={cw - 2} height={ch - 2} rx="6" fill={f?.fill ?? "none"} stroke={on === i ? t.ink : f ? "none" : t.grid} strokeWidth={on === i ? 2 : 1} />
                {f ? <T x={q.x + cw / 2} y={q.y + ch / 2} anchor="middle" size={13} weight={600} fill={f.ink}>{format(q.v!)}</T> : <circle cx={q.x + cw / 2} cy={q.y + ch / 2} r="2" fill={t.axis} />}
              </g>
            );
          })}
        </>
      )}
    </Frame>
  );
}
