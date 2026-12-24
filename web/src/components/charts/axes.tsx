import { T } from "./Frame";
import { linear, logScale, logTicks, niceTicks, textWidth } from "./geometry";
import type { ChartTheme } from "./shared";

export type Format = (v: number) => string;
/** Money ticks: €0, €25M, €1.2B. */
export const eurTick: Format = (v) => (v === 0 ? "€0" : Math.abs(v) >= 1000 ? `€${+(v / 1000).toFixed(1)}B` : Math.abs(v) >= 1 ? `€${+v.toFixed(1)}M` : `€${Math.round(v * 1000)}K`);
/** "+€24M", "−€4.8M": whole millions from 10 up. */
export const signedEur: Format = (v) => { const a = Math.abs(v); return `${v > 0 ? "+" : v < 0 ? "−" : ""}${eurTick(a >= 10 && a < 1000 ? Math.round(a) : a)}`; };
/** Plain ticks with no trailing zeros. */
export const numTick: Format = (v) => String(+v.toFixed(2)).replace("-", "−");

export interface Axis { ticks: number[]; lo: number; hi: number; log: boolean; scale: (r0: number, r1: number) => (v: number) => number }
/** Round axis around the values. `zero` starts it at 0; `log` needs values above 0. */
export function axis(values: number[], n: number, { zero = false, log = false } = {}): Axis {
  const lo = Math.min(...values), hi = Math.max(...values);
  const useLog = log && lo > 0;
  const ticks = useLog ? logTicks(lo, hi) : niceTicks(zero ? Math.min(0, lo) : lo, hi, n);
  const a = ticks[0], b = ticks[ticks.length - 1];
  return { ticks, lo: a, hi: b, log: useLog, scale: (r0, r1) => (useLog ? logScale(a, b, r0, r1) : linear(a, b, r0, r1)) };
}
export const leftMargin = (a: Axis, f: Format) => Math.ceil(Math.max(...a.ticks.map((v) => textWidth(f(v))))) + 10;

interface GridProps { t: ChartTheme; x?: Axis; y?: Axis; X: (v: number) => number; Y: (v: number) => number; fx?: Format; fy?: Format; box: { l: number; r: number; t: number; b: number }; xLabel?: string; yLabel?: string }
/** Grid lines, tick labels and axis names for a plot whose edges are `box`. */
export function Grid({ t, x, y, X, Y, fx = numTick, fy = numTick, box, xLabel, yLabel }: GridProps) {
  let last = -Infinity;                           // skip x labels that would touch the one before
  return (
    <g>
      {y?.ticks.map((v) => (
        <g key={`y${v}`}><line x1={box.l} x2={box.r} y1={Y(v)} y2={Y(v)} stroke={t.grid} /><T x={box.l - 8} y={Y(v)} anchor="end" fill={t.ink2}>{fy(v)}</T></g>
      ))}
      {x?.ticks.map((v) => {
        const s = fx(v), w = textWidth(s), at = X(v), show = at - w / 2 > last + 8;
        if (show) last = at + w / 2;
        return (
          <g key={`x${v}`}><line x1={at} x2={at} y1={box.t} y2={box.b} stroke={t.grid} />{show && <T x={at} y={box.b + 14} anchor="middle" fill={t.ink2}>{s}</T>}</g>
        );
      })}
      {xLabel && <T x={box.r} y={box.b + 33} anchor="end" weight={500} fill={t.ink2}>{`${xLabel}${x?.log ? " (steps get bigger)" : ""} →`}</T>}
      {yLabel && <T x={0} y={box.t - 14} weight={500} fill={t.ink2}>{`↑ ${yLabel}${y?.log ? " (steps get bigger)" : ""}`}</T>}
    </g>
  );
}
