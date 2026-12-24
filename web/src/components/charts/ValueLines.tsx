import { useId } from "react";
import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { axis, eurTick, Grid, leftMargin, type Format } from "./axes";
import { fitText, linear, segments, surname, textWidth } from "./geometry";
import { useChart, type ChartProps, roomy } from "./shared";

/** x: an ISO date ("time") or a label such as a season ("steps"). A null y breaks the line. */
export interface LinePoint { x: string; y: number | null }
export interface LineSeries { name: string; points: LinePoint[]; forecast?: { x: string; y: number; low?: number | null; high?: number | null } | null }
interface Props extends ChartProps { series: LineSeries[]; kind?: "time" | "steps"; yFormat?: Format; tipFormat?: Format; yLabel?: string; ariaLabel?: string; /** Start the y axis at 0 (default). */ zero?: boolean }

const month = (d: string) => new Date(d).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
/** One to four lines: prices over the years or a stat by season, with an optional 12-month forecast. */
export default function ValueLines({ series, kind = "time", yFormat = eurTick, tipFormat = yFormat, yLabel, ariaLabel, zero = true, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c, clip = useId();
  const s = series.map((x, k) => ({ ...x, k, pts: x.points.filter((p) => p.y !== null) })).filter((x) => x.pts.length);
  const steps = kind === "steps" ? [...new Set(series.flatMap((x) => x.points.map((p) => p.x)))].sort() : [];
  const seen = steps.map((x) => series.some((l) => l.points.some((p) => p.x === x && p.y !== null)));
  steps.splice(seen.lastIndexOf(true) + 1);
  steps.splice(0, Math.max(0, seen.indexOf(true)));      // no empty seasons at either end; gaps in between stay
  const time = (x: string) => (kind === "steps" ? steps.indexOf(x) : Date.parse(x));
  if (!s.length || new Set(s.flatMap((x) => x.pts.map((p) => p.x))).size < 2) return <NoChart>Not enough history to draw a line.</NoChart>;
  const phone = W < 560, many = s.length > 1;
  const ys = s.flatMap((x) => [...x.pts.map((p) => p.y!), ...(x.forecast ? [x.forecast.high ?? x.forecast.y, x.forecast.low ?? x.forecast.y] : [])]);
  const ts = [...s.flatMap((x) => [...x.pts.map((p) => time(p.x)), ...(x.forecast ? [time(x.forecast.x)] : [])]), ...(kind === "steps" ? [0, steps.length - 1] : [])];
  const t0 = Math.min(...ts), t1 = Math.max(...ts), ay = axis(ys, phone ? 4 : 5, { zero });
  const fc = s.some((x) => x.forecast);
  const items = [...(many ? s.map((x) => ({ label: x.name, color: t.series[x.k], shape: "dot" as const })) : []), ...(fc ? [{ label: many ? "Forecast" : "Forecast and likely range", color: many ? t.axis : t.series[1], shape: "dash" as const }] : [])];
  const lg = legend(items, W, t.ink2), top = lg.h + (yLabel ? 28 : 12), H = c.H ?? (phone ? 260 : roomy(W, 300)) + lg.h, B = 28;
  const ends0 = s.map((x) => { const p = x.pts[x.pts.length - 1]; return { x, text: many ? fitText(surname(x.name), phone ? 70 : 110, 12, 600) : "", y: x.forecast ? x.forecast.y : p.y! }; });
  const Y = ay.scale(H - B, top);
  // name lines at their ends only if the ends sit apart; otherwise the legend does it
  const ys2 = ends0.map((e) => Y(e.y)).sort((a, b) => a - b), named = many && ys2.every((y, i) => !i || y - ys2[i - 1] >= 13);
  const L = leftMargin(ay, yFormat), R = named ? Math.max(...ends0.map((e) => textWidth(e.text, 12, 600))) + 16 : kind === "steps" ? 24 : 16;
  const X0 = linear(t0, t1, L + (kind === "steps" ? 12 : 0), W - R), X = (x: string) => X0(time(x));
  const years = kind === "time" ? Array.from({ length: new Date(t1).getUTCFullYear() - new Date(t0).getUTCFullYear() }, (_, i) => new Date(t0).getUTCFullYear() + 1 + i) : [];
  const gap = kind === "time" ? (W - L - R) / (years.length || 1) : (W - L - R) / (steps.length - 1 || 1), every = Math.max(1, Math.ceil((kind === "time" ? 40 : 58) / gap));
  const xs = [...new Set(s.flatMap((x) => x.pts.map((p) => p.x)))].sort((a, b) => time(a) - time(b));
  const at = (x: (typeof s)[number], d: string) => (kind === "steps" ? x.pts.find((p) => p.x === d) : [...x.pts].reverse().find((p) => time(p.x) <= time(d)));   // a price holds until the next valuation
  const marks: Mark[] = [...xs.map((d) => ({ x: X(d), y: Math.min(...s.map((x) => at(x, d)?.y).filter((v): v is number => v != null).map(Y)) - 4,
    tip: { title: kind === "time" ? month(d) : d, lines: s.map((x) => ({ label: many ? x.name : "", value: at(x, d) ? tipFormat(at(x, d)!.y!) : kind === "steps" ? "not recorded" : "–", color: many ? t.series[x.k] : undefined })) } })),
    ...(fc ? [{ x: X(s.find((x) => x.forecast)!.forecast!.x), y: Math.min(...s.filter((x) => x.forecast).map((x) => Y(x.forecast!.high ?? x.forecast!.y))), tip: { title: `${month(s.find((x) => x.forecast)!.forecast!.x)} (forecast)`, lines: s.filter((x) => x.forecast).map((x) => ({ label: `${many ? `${x.name}, ` : ""}${x.forecast!.low != null && x.forecast!.high != null ? `likely ${tipFormat(x.forecast!.low)} – ${tipFormat(x.forecast!.high)}` : ""}`, value: tipFormat(x.forecast!.y), color: many ? t.series[x.k] : undefined })) } }] : [])];
  const cut = L + (W - R - L) * c.grow;
  // the forecast's label goes above its range, or below when the line runs through that spot
  const f0 = many ? null : s[0].forecast, fText = f0 && `Forecast ${yFormat(+f0.y.toPrecision(2))}`;
  let fy = f0 ? Math.max(top + 4, Y(f0.high ?? f0.y) - 11) : 0;
  if (f0 && fText) {
    const from = X(f0.x) - textWidth(fText, 12, 600) - 6, end = s[0].pts[s[0].pts.length - 1], y0 = Y(end.y!), x0 = X(end.x), slope = (Y(f0.y) - y0) / (X(f0.x) - x0 || 1);
    if (s[0].pts.some((p) => X(p.x) > from && Math.abs(Y(p.y!) - fy) < 12) || Array.from({ length: 12 }, (_, i) => i / 12).some((q) => { const x = from + q * (X(f0.x) - from); return x > x0 && Math.abs(y0 + slope * (x - x0) - fy) < 12; })) fy = Math.min(H - B - 8, Y(f0.low ?? f0.y) + 13);
  }
  return (
    <Frame c={c} H={H} marks={marks} snap="x" label={ariaLabel ?? `${yLabel ?? "Value"} over time: ${s.map((x) => `${x.name} from ${tipFormat(x.pts[0].y!)} to ${tipFormat(x.pts[x.pts.length - 1].y!)}`).join(", ")}`}>
      {(on) => (
        <>
          {lg.node}
          <Grid t={t} y={ay} X={X0} Y={Y} fy={yFormat} box={{ l: L, r: W - R, t: top, b: H - B }} yLabel={yLabel} />
          {years.filter((_, i) => (years.length - 1 - i) % every === 0).map((y) => <T key={y} x={X0(Date.parse(`${y}-01-01`))} y={H - B + 15} anchor="middle" fill={t.ink2}>{y}</T>)}
          {steps.filter((_, i) => (steps.length - 1 - i) % every === 0).map((d) => <T key={d} x={X(d)} y={H - B + 15} anchor="middle" fill={t.ink2}>{d.replace(/^(\d{2})(\d{2})-\d{2}(\d{2})$/, "$1$2-$3")}</T>)}
          {on !== null && <line x1={marks[on].x} x2={marks[on].x} y1={top} y2={H - B} stroke={t.axis} />}
          {c.grow < 1 && <defs><clipPath id={clip}><rect x={0} y={0} width={cut} height={H} /></clipPath></defs>}
          <g clipPath={c.grow < 1 ? `url(#${clip})` : undefined}>
            {[...s].reverse().map((x) => {
              const col = t.series[x.k], last = x.pts[x.pts.length - 1], f = x.forecast, fcol = many ? col : t.series[1];
              return (
                <g key={x.name}>
                  {segments(x.points, (p) => p.y !== null).map((g) => <polyline key={g[0].x} points={g.map((p) => `${X(p.x)},${Y(p.y!)}`).join(" ")} fill="none" stroke={col} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />)}
                  {kind === "steps" && x.pts.map((p) => <circle key={p.x} cx={X(p.x)} cy={Y(p.y!)} r="5" fill={col} stroke={t.surface} strokeWidth="2" />)}
                  {f && <line x1={X(last.x)} y1={Y(last.y!)} x2={X(f.x)} y2={Y(f.y)} stroke={fcol} strokeWidth="2" strokeDasharray="5 5" />}
                  {f && !many && f.low != null && f.high != null && <line x1={X(f.x)} x2={X(f.x)} y1={Y(f.low)} y2={Y(f.high)} stroke={fcol} strokeWidth="2" />}
                  {f && <circle cx={X(f.x)} cy={Y(f.y)} r="5" fill={fcol} stroke={t.surface} strokeWidth="2" />}
                  {kind === "time" && <circle cx={X(last.x)} cy={Y(last.y!)} r="4.5" fill={col} stroke={t.surface} strokeWidth="2" />}
                </g>
              );
            })}
          </g>
          {on !== null && on < xs.length && s.map((x) => { const p = at(x, xs[on]); return p && <circle key={x.name} cx={X(p.x)} cy={Y(p.y!)} r="6" fill={t.series[x.k]} stroke={t.surface} strokeWidth="2" />; })}
          {c.reveal > 0 && (many ? named && ends0.map((e) => <T key={e.x.name} x={(e.x.forecast ? X(e.x.forecast.x) : X(e.x.pts[e.x.pts.length - 1].x)) + 9} y={Y(e.y)} weight={600} fill={t.ink} halo={t.surface} o={c.reveal}>{e.text}</T>)
            : f0 && <T x={X(f0.x) + 4} y={fy} anchor="end" weight={600} fill={t.ink} halo={t.surface} o={c.reveal}>{fText}</T>)}
        </>
      )}
    </Frame>
  );
}
