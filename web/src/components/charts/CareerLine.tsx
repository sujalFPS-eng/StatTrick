import { useId } from "react";
import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { axis, eurTick, Grid, leftMargin } from "./axes";
import { fitText, linear, textWidth } from "./geometry";
import { roomy, useChart, type ChartProps } from "./shared";

type Pt = [date: string, value: number];
interface Props extends ChartProps {
  points: Pt[];
  /** The date of the first price at each club, in order. */
  moves: string[];
  /** Club names for the strip under the line; null draws a question mark. Left out: numbers. */
  clubs?: (string | null)[];
  /** A wrong guess, drawn over the line to compare. */
  ghost?: { name: string; points: Pt[] } | null;
  /** Whose line it is; "Mystery player" while it's a secret. */
  name: string;
}
const month = (d: string) => new Date(d).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
const top1 = (p: Pt[]) => p.reduce((a, b) => (b[1] > a[1] ? b : a));

/** A career as one line: market value over the years, with a strip below for the time spent at each club. */
export default function CareerLine({ points, moves, clubs, ghost, name, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c, clip = useId();
  if (points.length < 2) return <NoChart>Not enough history to draw a line.</NoChart>;
  const phone = W < 560, all = [...points, ...(ghost?.points ?? [])], T0 = (d: string) => Date.parse(d);
  const lg = legend(ghost ? [{ label: name, color: t.series[0], shape: "bar" }, { label: ghost.name, color: t.series[1], shape: "dash" }] : [], W, t.ink2);
  const STRIP = 26, H = c.H ?? (phone ? 270 : roomy(W, 330)) + lg.h, top = lg.h + 24, B = 28 + STRIP + 8;
  const ay = axis(all.map((p) => p[1]), phone ? 4 : 5, { zero: true }), Y = ay.scale(H - B, top), L = Math.max(leftMargin(ay, eurTick), 34), R = 20;
  const ts = all.map((p) => T0(p[0])), t0 = Math.min(...ts), t1 = Math.max(...ts), X = linear(t0, t1, L, W - R);
  const years = Array.from({ length: new Date(t1).getUTCFullYear() - new Date(t0).getUTCFullYear() }, (_, i) => new Date(t0).getUTCFullYear() + 1 + i);
  const every = Math.max(1, Math.ceil(40 / ((W - L - R) / (years.length || 1))));
  const end = X(T0(points[points.length - 1][0])), sy = H - B + 8;
  // a move made since the last price has no length yet: it still gets a stub to stand on
  const cells = moves.map((d, i) => { const x = X(T0(d)), to = i + 1 < moves.length ? X(T0(moves[i + 1])) : Math.max(end, x + 16); return { x, w: Math.max(3, to - x), club: clubs?.[i] }; });
  const peak = top1(points), gPeak = ghost ? top1(ghost.points) : null, cut = L + (W - R + 16 - L) * c.grow;
  const label = (p: Pt) => `Peak ${eurTick(p[1] >= 10 ? Math.round(p[1]) : p[1])}`, px = (p: Pt) => { const w = textWidth(label(p), 12, 600) / 2; return Math.min(W - R - w, Math.max(L + w + 2, X(T0(p[0])))); };
  const near = gPeak && Math.abs(px(gPeak) - px(peak)) < 90 && Math.abs(Y(gPeak[1]) - Y(peak[1])) < 16;
  const line = (ps: Pt[]) => ps.map((p) => `${X(T0(p[0]))},${Y(p[1])}`).join(" ");
  const clubAt = (d: string) => { let i = moves.length - 1; while (i > 0 && moves[i] > d) i--; return i; };
  const marks: Mark[] = points.map((p) => { const i = clubAt(p[0]); return { x: X(T0(p[0])), y: Y(p[1]) - 4, tip: { title: month(p[0]), lines: [{ label: "", value: eurTick(p[1]) }], note: clubs ? clubs[i] ?? "Hidden club" : `Club ${i + 1} of ${moves.length}` } }; });
  return (
    <Frame c={c} H={H} marks={marks} snap="x"
           label={`${name}'s market value from ${month(points[0][0])} (${eurTick(points[0][1])}) to ${month(points[points.length - 1][0])} (${eurTick(points[points.length - 1][1])}), highest ${eurTick(peak[1])} in ${month(peak[0])}, ${moves.length} club spells${clubs ? `: ${clubs.map((x) => x ?? "hidden").join(", ")}` : ""}${ghost && gPeak ? `. ${ghost.name}'s highest was ${eurTick(gPeak[1])} in ${month(gPeak[0])}` : ""}`}>
      {(on) => (
        <>
          {lg.node}
          <Grid t={t} y={ay} X={X} Y={Y} fy={eurTick} box={{ l: L, r: W - R, t: top, b: H - B }} />
          {years.filter((_, i) => (years.length - 1 - i) % every === 0).map((y) => <T key={y} x={X(Date.parse(`${y}-01-01`))} y={H - 12} anchor="middle" fill={t.ink2}>{y}</T>)}
          {c.grow < 1 && <defs><clipPath id={clip}><rect x={0} y={0} width={cut} height={H} /></clipPath></defs>}
          <g clipPath={c.grow < 1 ? `url(#${clip})` : undefined}>
            {cells.map((s, i) => {
              const hidden = !!clubs && s.club === null, fill = hidden ? t.series[1] : i % 2 ? t.underTint : t.series[0], ink = hidden || i % 2 ? "#0E1424" : "#FFFFFF";
              const text = !clubs ? String(i + 1) : hidden ? "?" : fitText(s.club ?? "", s.w - 10, 12, 600), full = clubs && !hidden ? (text.length >= Math.min(4, s.club?.length ?? 0) + (text.endsWith("…") ? 1 : 0) ? text : String(i + 1)) : text;
              return (
                <g key={i}>
                  {i > 0 && <line x1={s.x} x2={s.x} y1={top} y2={sy} stroke={t.axis} strokeDasharray="2 4" />}
                  <rect x={s.x + (i ? 1 : 0)} y={sy} width={Math.max(2, s.w - 1)} height={STRIP} rx={4} fill={fill} />
                  {textWidth(full, 12, 600) <= s.w - 4 && <T x={s.x + s.w / 2} y={sy + STRIP / 2} anchor="middle" weight={600} fill={ink}>{full}</T>}
                </g>
              );
            })}
            {ghost && <polyline points={line(ghost.points)} fill="none" stroke={t.series[1]} strokeWidth="2" strokeDasharray="5 5" strokeLinejoin="round" />}
            <polyline points={line(points)} fill="none" stroke={t.series[0]} strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" />
            <circle cx={X(T0(peak[0]))} cy={Y(peak[1])} r="5" fill={t.series[0]} stroke={t.surface} strokeWidth="2" />
          </g>
          {c.reveal > 0 && <T x={px(peak)} y={Y(peak[1]) - 14} anchor="middle" weight={600} fill={t.ink} halo={t.surface} o={c.reveal}>{label(peak)}</T>}
          {c.reveal > 0 && gPeak && !near && <T x={px(gPeak)} y={Y(gPeak[1]) - 14} anchor="middle" weight={600} fill={t.over} halo={t.surface} o={c.reveal}>{label(gPeak)}</T>}
          {on !== null && <><line x1={marks[on].x} x2={marks[on].x} y1={top} y2={H - B} stroke={t.axis} /><circle cx={marks[on].x} cy={marks[on].y + 4} r="6" fill={t.series[0]} stroke={t.surface} strokeWidth="2" /></>}
        </>
      )}
    </Frame>
  );
}

/** Lines of text that appear one after another as `progress` runs: the clues under the line in a challenge clip. */
export function ClueLines({ lines, from, ...size }: ChartProps & { lines: { label: string; text: string }[]; /** Progress at which the first line appears. */ from: number }) {
  const c = useChart(size), { W, theme: t } = c, rows = lines.map((l) => ({ ...l, wrapped: wrap(l.text, W, 17) }));
  let y = 0;
  const at = rows.map((r) => { const top = y; y += 24 + r.wrapped.length * 23 + 10; return top; });
  const step = (1 - from) / Math.max(1, rows.length);
  return (
    <Frame c={c} H={y} label={lines.map((l) => `${l.label}: ${l.text}`).join(". ")}>
      {() => rows.map((r, i) => {
        const o = Math.min(1, Math.max(0, (c.grow - from - step * i) / (step * 0.7)));
        return o > 0 && (
          <g key={r.label} opacity={o}>
            <T x={0} y={at[i] + 10} size={13} weight={600} fill={t.ink2}>{r.label}</T>
            {r.wrapped.map((s, k) => <T key={k} x={0} y={at[i] + 33 + k * 23} size={17} weight={700} fill={t.ink}>{s}</T>)}
          </g>
        );
      })}
    </Frame>
  );
}
function wrap(text: string, max: number, size: number): string[] {
  const out: string[] = [];
  for (const w of text.split(" ")) {
    const last = out[out.length - 1];
    if (last !== undefined && textWidth(`${last} ${w}`, size, 700) <= max) out[out.length - 1] = `${last} ${w}`; else out.push(w);
  }
  return out;
}
