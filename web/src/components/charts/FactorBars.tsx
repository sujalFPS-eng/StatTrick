import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { eurTick } from "./axes";
import { barPath, fitText, linear, textWidth } from "./geometry";
import { useChart, type ChartProps } from "./shared";

export interface Factor { name: string; label: string; value: number }
interface Props extends ChartProps {
  factors: Factor[];
  /** share: lengths relative to the largest (= 100). effect: log contributions around a centre line, shown as "+58%". */
  mode?: "share" | "effect";
  /** effect mode: the starting and final prices in €M, printed above and below. */
  from?: { label: string; value: number }; to?: { label: string; value: number };
}
const effect = (v: number) => { const p = Math.round(Math.expm1(v) * 100); return `${p > 0 ? "+" : p < 0 ? "−" : ""}${Math.abs(p)}%`; };

/** The model's price factors, from player_detail.why. */
export const FACTOR_LABELS: Record<string, string> = { age: "Age", output: "Output", experience: "Minutes played", league: "League", position: "Position", coverage: "How much detailed data we have" };
const SHORT_LABELS: Record<string, string> = { experience: "Minutes", coverage: "Detailed data" };
/** Props for "Why this price" from the API's log contributions, biggest effect first. */
export function whyFactors(why: Record<string, number>) {
  const factors = Object.entries(why).filter(([k]) => k !== "base").map(([name, value]) => ({ name, label: FACTOR_LABELS[name] ?? name, value })).sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
  return { mode: "effect" as const, factors, from: { label: "Typical player", value: Math.expm1(why.base) }, to: { label: "Model price", value: Math.expm1(Object.values(why).reduce((a, b) => a + b, 0)) } };
}

export default function FactorBars({ factors: all, mode = "share", from, to, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c, snug = c.fixed && !!c.H;
  if (!all.length) return <NoChart>No breakdown for this player.</NoChart>;
  const eff = mode === "effect", top = Math.max(...all.map((f) => Math.abs(f.value)), 1e-9), show = (v: number) => (eff ? effect(v) : `${Math.round((v / top) * 100)}`);
  // a video has no room for factors that change nothing, and puts names beside the bars so both can be large
  const factors = snug ? all.filter((f) => show(f.value).replace(/\D/g, "") !== "0") : all, name = (f: Factor) => (snug ? SHORT_LABELS[f.name] ?? f.label : f.label), fs = snug ? 14 : 13;
  const phone = W < 480 && !snug, L = phone ? 0 : Math.min(230, Math.max(...factors.map((f) => textWidth(name(f), fs, 500))) + 14), tipW = snug ? 58 : 52;
  const lg = legend(eff ? [{ label: "Raises the price", color: t.under }, { label: "Lowers it", color: t.over }] : [], W, t.ink2);
  const ends = (from ? 28 : 0) + (to ? 28 : 0) + (eff ? 20 : 0), rowH = snug ? Math.max(20, Math.min(54, (c.H! - lg.h - ends) / factors.length)) : phone ? 42 : 30, bh = snug ? Math.min(30, rowH * 0.6) : 16;
  const lo = eff ? Math.min(0, ...factors.map((f) => f.value)) : 0, hi = eff ? Math.max(0, ...factors.map((f) => f.value)) : top;
  const X = linear(lo, hi || 1e-9, L + (lo < 0 ? tipW : 0), W - tipW), y0 = lg.h + (from ? 28 : 0), y1 = y0 + factors.length * rowH, H = y1 + (to ? 28 : 0) + (eff ? 20 : 0);
  const marks: Mark[] = factors.map((f, i) => ({ x: 0, y: y0 + i * rowH, w: W, h: rowH, tip: { title: f.label, lines: [{ label: eff ? "effect on the price" : "relative influence (largest = 100)", value: show(f.value) }] } }));
  return (
    <Frame c={c} H={H} marks={marks} label={`${from ? `${from.label} ${eurTick(from.value)}. ` : ""}${factors.map((f) => `${f.label} ${show(f.value)}`).join(", ")}${to ? `. ${to.label} ${eurTick(to.value)}` : ""}`}>
      {(on) => (
        <>
          {lg.node}
          {from && <T x={0} y={lg.h + 11} size={fs} weight={600} fill={t.ink}>{`${from.label}: ${eurTick(+from.value.toPrecision(3))}`}</T>}
          {factors.map((f, i) => {
            const y = y0 + i * rowH + (phone ? 28 : rowH / 2), x1 = X(f.value * c.grow), neg = f.value < 0;
            return (
              <g key={f.name}>
                {on === i && <rect x={0} y={y0 + i * rowH} width={W} height={rowH} rx="6" fill={t.soft} fillOpacity="0.4" />}
                <T x={0} y={phone ? y - 17 : y} size={fs} weight={500} fill={t.ink}>{fitText(name(f), phone ? W : L - 10, fs, 500)}</T>
                <line x1={X(0)} x2={X(0)} y1={phone ? y - 10 : y0 + i * rowH} y2={phone ? y + 10 : y0 + (i + 1) * rowH} stroke={t.axis} />
                <path d={barPath(X(0), x1, y - bh / 2, bh)} fill={neg ? t.over : eff ? t.under : t.series[0]} />
                <T x={x1 + (neg ? -7 : 7)} y={y} anchor={neg ? "end" : "start"} size={fs} weight={700} fill={t.ink} o={c.reveal}>{show(f.value)}</T>
              </g>
            );
          })}
          {to && <T x={0} y={y1 + 14} size={fs} weight={700} fill={t.ink} o={c.reveal}>{`${to.label}: ${eurTick(+to.value.toPrecision(3))}`}</T>}
          {eff && <T x={0} y={H - 8} fill={t.ink2}>Effects multiply, so they don't add up.</T>}
        </>
      )}
    </Frame>
  );
}
