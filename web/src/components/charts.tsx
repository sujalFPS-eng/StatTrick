/* Small hand-drawn SVG charts (no chart library: keeps the bundle small, unlike Plotly).
   Series colours are validated for colour-blind separation and 3:1 contrast on white. */
import { useEffect, useRef, useState } from "react";
import { eur } from "../lib/format";

export const SERIES = ["#2448E0", "#D9590A", "#0F8F6F", "#8A3FD1"];
const GRID = "#DCE1EA";
const AXIS = "#8A93A8";
const INK = "#0E1424";
const INK2 = "#3C4459";

/* ---------- radar: percentiles 0–100 for up to 4 players ---------- */
export function Radar({ axes, series }: { axes: string[]; series: { name: string; values: number[] }[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const size = 340, c = size / 2, r = 118, n = axes.length;
  const pt = (i: number, v: number) => {
    const a = -Math.PI / 2 + (2 * Math.PI * i) / n;
    return [c + Math.cos(a) * r * (v / 100), c + Math.sin(a) * r * (v / 100)];
  };
  if (n < 3) return <p className="muted small">Too few shared stats to draw a radar.</p>;
  return (
    <figure style={{ margin: 0 }}>
      <svg viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`Percentile radar: ${series.map((s) => s.name).join(", ")}`} style={{ width: "100%", maxWidth: 380, display: "block", margin: "0 auto" }}>
        {[25, 50, 75, 100].map((g) => (
          <polygon key={g} points={axes.map((_, i) => pt(i, g).join(",")).join(" ")} fill="none" stroke={GRID} strokeWidth="1" />
        ))}
        {axes.map((a, i) => {
          const [x, y] = pt(i, 100), [lx, ly] = pt(i, 122);
          return (
            <g key={a}>
              <line x1={c} y1={c} x2={x} y2={y} stroke={GRID} />
              <text x={lx} y={ly} fontSize="11.5" fill={INK2} textAnchor={Math.abs(lx - c) < 8 ? "middle" : lx > c ? "start" : "end"} dominantBaseline="middle">{a}</text>
            </g>
          );
        })}
        {series.map((s, k) => (
          <g key={s.name} opacity={hover === null || hover === k ? 1 : 0.25}>
            <polygon points={s.values.map((v, i) => pt(i, v).join(",")).join(" ")} fill={SERIES[k]} fillOpacity="0.12" stroke={SERIES[k]} strokeWidth="2" strokeLinejoin="round" />
            {s.values.map((v, i) => {
              const [x, y] = pt(i, v);
              return <circle key={i} cx={x} cy={y} r="4" fill={SERIES[k]} stroke="#fff" strokeWidth="2"><title>{`${s.name} · ${axes[i]}: ${v}th percentile`}</title></circle>;
            })}
          </g>
        ))}
      </svg>
      {series.length > 1 && (
        <figcaption className="chips" style={{ justifyContent: "center", marginTop: 8 }}>
          {series.map((s, k) => (
            <button key={s.name} type="button" className="chip" style={{ border: "none", cursor: "pointer", background: "#EEF1F6", color: INK, display: "inline-flex", alignItems: "center", gap: 6 }}
                    onMouseEnter={() => setHover(k)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(k)} onBlur={() => setHover(null)}>
              <span aria-hidden="true" style={{ width: 10, height: 10, borderRadius: 3, background: SERIES[k] }} />{s.name}
            </button>
          ))}
        </figcaption>
      )}
    </figure>
  );
}

/* ---------- value over time with the 12-month forecast as a whisker ---------- */
export function ValueLine({ points, forecast }: {
  points: { date: string; value_m: number | null }[];
  forecast?: { date: string; mid: number; low?: number | null; high?: number | null } | null;
}) {
  const [hi, setHi] = useState<number | null>(null);
  const pts = points.filter((p): p is { date: string; value_m: number } => p.value_m !== null);
  if (pts.length < 2) return <p className="muted small">Not enough valuation history to draw.</p>;
  const W = 960, H = 280, L = 60, R = 24, T = 16, B = 30;
  const t = (d: string) => Date.parse(d);
  const xs = [...pts.map((p) => t(p.date)), ...(forecast ? [t(forecast.date)] : [])];
  const ys = [...pts.map((p) => p.value_m), ...(forecast ? [forecast.high ?? forecast.mid, forecast.low ?? forecast.mid] : [])];
  const x0 = Math.min(...xs), x1 = Math.max(...xs), yMax = Math.max(...ys) * 1.1 || 1;
  const X = (d: string) => L + ((t(d) - x0) / (x1 - x0 || 1)) * (W - L - R);
  const Y = (v: number) => T + (1 - v / yMax) * (H - T - B);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * yMax);
  const years = Array.from(new Set(xs.map((v) => new Date(v).getUTCFullYear())));
  const last = pts[pts.length - 1];
  const nearest = (mx: number) => pts.reduce((b, p, i) => (Math.abs(X(p.date) - mx) < Math.abs(X(pts[b].date) - mx) ? i : b), 0);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Transfermarkt value over time with 12-month forecast" style={{ width: "100%", display: "block" }}
         onMouseMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); setHi(nearest(((e.clientX - r.left) / r.width) * W)); }}
         onMouseLeave={() => setHi(null)}>
      {ticks.map((v) => (
        <g key={v}>
          <line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} stroke={GRID} />
          <text x={L - 8} y={Y(v)} fontSize="11" fill={INK2} textAnchor="end" dominantBaseline="middle">{eur(v)}</text>
        </g>
      ))}
      {years.map((y) => {
        const d = `${y}-01-01`;
        if (t(d) < x0 || t(d) > x1) return null;
        return <text key={y} x={X(d)} y={H - 8} fontSize="11" fill={INK2} textAnchor="middle">{y}</text>;
      })}
      <polyline points={pts.map((p) => `${X(p.date)},${Y(p.value_m)}`).join(" ")} fill="none" stroke={SERIES[0]} strokeWidth="2" strokeLinejoin="round" />
      {forecast && (
        <g>
          <line x1={X(last.date)} y1={Y(last.value_m)} x2={X(forecast.date)} y2={Y(forecast.mid)} stroke={SERIES[1]} strokeWidth="2" strokeDasharray="5 5" />
          {forecast.low != null && forecast.high != null && (
            <line x1={X(forecast.date)} x2={X(forecast.date)} y1={Y(forecast.low)} y2={Y(forecast.high)} stroke={SERIES[1]} strokeWidth="2" />
          )}
          <circle cx={X(forecast.date)} cy={Y(forecast.mid)} r="5" fill={SERIES[1]} stroke="#fff" strokeWidth="2" />
          <text x={X(forecast.date) - 8} y={Y(forecast.mid) - 12} fontSize="11.5" fill={INK} textAnchor="end">Forecast {eur(forecast.mid)}</text>
        </g>
      )}
      {hi !== null && (
        <g pointerEvents="none">
          <line x1={X(pts[hi].date)} x2={X(pts[hi].date)} y1={T} y2={H - B} stroke={AXIS} strokeDasharray="3 3" />
          <circle cx={X(pts[hi].date)} cy={Y(pts[hi].value_m)} r="5" fill={SERIES[0]} stroke="#fff" strokeWidth="2" />
          <text x={Math.min(X(pts[hi].date) + 8, W - 120)} y={T + 12} fontSize="12" fill={INK} fontWeight="600">
            {pts[hi].date.slice(0, 7)} · {eur(pts[hi].value_m)}
          </text>
        </g>
      )}
    </svg>
  );
}

/* ---------- performance value vs market value, one dot per player ---------- */
export interface Dot { name: string; x: number; y: number; group: -1 | 0 | 1; sub?: string }
const DOT_GROUPS: Record<string, { color: string; label: string }> = {
  "1": { color: SERIES[2], label: "Priced below fair band" },
  "0": { color: "#8A93A8", label: "Inside band" },
  "-1": { color: SERIES[1], label: "Priced above fair band" },
};
export function ValueScatter({ dots, onPick }: { dots: Dot[]; onPick?: (name: string) => void }) {
  const [hi, setHi] = useState<Dot | null>(null);
  const W = 960, H = 420, L = 64, R = 24, T = 32, B = 48;
  const max = Math.max(1, ...dots.flatMap((d) => [d.x, d.y])) * 1.08;
  const X = (v: number) => L + (v / max) * (W - L - R);
  const Y = (v: number) => T + (1 - v / max) * (H - T - B);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  const present = Object.keys(DOT_GROUPS).filter((g) => dots.some((d) => String(d.group) === g));
  return (
    <figure style={{ margin: 0 }}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Market value against performance value" style={{ width: "100%", display: "block" }}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} stroke={GRID} />
            <text x={L - 8} y={Y(v)} fontSize="11" fill={INK2} textAnchor="end" dominantBaseline="middle">{eur(v)}</text>
            <text x={X(v)} y={H - B + 18} fontSize="11" fill={INK2} textAnchor="middle">{eur(v)}</text>
          </g>
        ))}
        <line x1={X(0)} y1={Y(0)} x2={X(max)} y2={Y(max)} stroke={AXIS} strokeDasharray="4 4" />
        <text x={W - R} y={H - 6} fontSize="11.5" fill={INK2} textAnchor="end">Performance value (model) →</text>
        <text x={L} y={14} fontSize="11.5" fill={INK2}>↑ Market value</text>
        {dots.map((d) => (
          <circle key={d.name} cx={X(d.x)} cy={Y(d.y)} r={hi?.name === d.name ? 8 : 6} fill={DOT_GROUPS[String(d.group)].color} stroke="#fff" strokeWidth="2"
                  style={{ cursor: onPick ? "pointer" : "default" }} tabIndex={0} aria-label={`${d.name}: performance ${eur(d.x)}, market ${eur(d.y)}`}
                  onMouseEnter={() => setHi(d)} onMouseLeave={() => setHi(null)} onFocus={() => setHi(d)} onBlur={() => setHi(null)}
                  onClick={() => onPick?.(d.name)} onKeyDown={(e) => e.key === "Enter" && onPick?.(d.name)} />
        ))}
        {hi && (
          <g pointerEvents="none">
            <rect x={Math.min(X(hi.x) + 10, W - 210)} y={Math.max(Y(hi.y) - 52, 4)} width="200" height="46" rx="8" fill={INK} />
            <text x={Math.min(X(hi.x) + 20, W - 200)} y={Math.max(Y(hi.y) - 52, 4) + 19} fontSize="12.5" fontWeight="600" fill="#fff">{hi.name}</text>
            <text x={Math.min(X(hi.x) + 20, W - 200)} y={Math.max(Y(hi.y) - 52, 4) + 36} fontSize="11.5" fill="#C3CADB">Model {eur(hi.x)} · Market {eur(hi.y)}</text>
          </g>
        )}
      </svg>
      <figcaption className="chips" style={{ marginTop: 6 }}>
        {present.map((g) => (
          <span key={g} className="small muted" style={{ display: "inline-flex", alignItems: "center", gap: 6, marginRight: 10 }}>
            <span aria-hidden="true" style={{ width: 10, height: 10, borderRadius: "50%", background: DOT_GROUPS[g].color }} />{DOT_GROUPS[g].label}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

/* ---------- fair band: where the market price sits against the model's band ---------- */
export function BandBar({ low, high, market }: { low: number; high: number; market: number }) {
  const lo = Math.min(low, market) * 0.85, hiV = Math.max(high, market) * 1.1;
  const pos = (v: number) => `${((v - lo) / (hiV - lo || 1)) * 100}%`;
  return (
    <div>
      <div className="band" role="img" aria-label={`Fair band ${eur(low)} to ${eur(high)}; market ${eur(market)}`}>
        <div className="fill" style={{ left: pos(low), width: `calc(${pos(high)} - ${pos(low)})` }} />
        <div className="dot" style={{ left: pos(market) }} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, color: INK2, marginTop: 6 }}>
        <span>Band {eur(low)} – {eur(high)}</span><span>● Market {eur(market)}</span>
      </div>
    </div>
  );
}

/* ---------- race trend: Race Score week by week, leaders coloured, the rest grey ---------- */
export function RaceTrend({ series }: { series: { name: string; points: { date: string; score: number }[] }[] }) {
  const dates = Array.from(new Set(series.flatMap((s) => s.points.map((p) => p.date)))).sort();
  if (dates.length < 2) return <p className="muted small">The week-by-week chart starts after the second weekly data run.</p>;
  const W = 960, H = 320, L = 44, R = 170, T = 16, B = 30;
  const all = series.flatMap((s) => s.points.map((p) => p.score));
  const lo = Math.max(0, Math.floor((Math.min(...all) - 5) / 10) * 10), hi = Math.min(100, Math.ceil((Math.max(...all) + 2) / 10) * 10);
  const X = (d: string) => L + (dates.indexOf(d) / (dates.length - 1)) * (W - L - R);
  const Y = (v: number) => T + (1 - (v - lo) / (hi - lo || 1)) * (H - T - B);
  const ticks = Array.from({ length: (hi - lo) / 10 + 1 }, (_, i) => lo + i * 10);
  const lead = series.slice(0, 4);
  // keep end labels apart: push down any label within 14px of the one above
  const ends = lead.map((s, k) => ({ k, s, y: Y(s.points[s.points.length - 1]?.score ?? lo) })).sort((a, b) => a.y - b.y);
  ends.forEach((e, i) => { if (i && e.y - ends[i - 1].y < 14) e.y = ends[i - 1].y + 14; });
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Race Score week by week for the current leaders" style={{ width: "100%", display: "block" }}>
      {ticks.map((v) => (
        <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} stroke={GRID} /><text x={L - 8} y={Y(v)} fontSize="11" fill={INK2} textAnchor="end" dominantBaseline="middle">{v}</text></g>
      ))}
      {dates.map((d, i) => (i === 0 || i === dates.length - 1 || dates.length <= 8) && (
        <text key={d} x={X(d)} y={H - 8} fontSize="11" fill={INK2} textAnchor="middle">{d.slice(5)}</text>
      ))}
      {series.slice(4).map((s) => (
        <polyline key={s.name} points={s.points.map((p) => `${X(p.date)},${Y(p.score)}`).join(" ")} fill="none" stroke="#B7BDCB" strokeWidth="1.5"><title>{s.name}</title></polyline>
      ))}
      {lead.map((s, k) => (
        <g key={s.name}>
          <polyline points={s.points.map((p) => `${X(p.date)},${Y(p.score)}`).join(" ")} fill="none" stroke={SERIES[k]} strokeWidth="2.5" strokeLinejoin="round" />
          {s.points.map((p) => <circle key={p.date} cx={X(p.date)} cy={Y(p.score)} r="4" fill={SERIES[k]} stroke="#fff" strokeWidth="2"><title>{`${s.name} · ${p.date}: ${p.score.toFixed(1)}`}</title></circle>)}
        </g>
      ))}
      {ends.map((e) => (
        <text key={e.s.name} x={W - R + 10} y={e.y} fontSize="12" fontWeight="600" fill={INK} dominantBaseline="middle">
          <tspan fill={SERIES[e.k]}>● </tspan>{e.s.name.split(" ").slice(-1)[0]}
        </text>
      ))}
    </svg>
  );
}

/* ---------- Chart Studio: one small panel per stat, one bar per player (each stat keeps its own scale) ---------- */
export function StatBars({ stats, rows, mode }: {
  stats: { key: string; label: string }[];
  rows: { player: string; values: Record<string, number | null> }[];
  mode: "value" | "percentile";
}) {
  // drawn at the container's real width so labels stay readable on phones
  const box = useRef<HTMLElement>(null);
  const [W, setW] = useState(960);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(300, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const narrow = W < 600;
  const rowH = 26, gap = 6, L = narrow ? 96 : 170, R = narrow ? 44 : 70, head = 26;
  const nameOf = (p: string) => (narrow ? p.split(" ").slice(-1)[0] : p);
  const panelH = head + rows.length * (rowH + gap) + 10;
  const H = stats.length * panelH;
  const fmt = (v: number) => (mode === "percentile" ? `${Math.round(v)}` : Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(2));
  return (
    <figure style={{ margin: 0 }} ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" style={{ width: "100%", display: "block" }}
           aria-label={`${mode === "percentile" ? "Percentiles" : "Values"} for ${rows.map((r) => r.player).join(", ")}`}>
        {stats.map((s, si) => {
          const y0 = si * panelH;
          const max = mode === "percentile" ? 100 : Math.max(1e-9, ...rows.map((r) => Math.abs(r.values[s.key] ?? 0))) * 1.05;
          const X = (v: number) => L + (Math.max(0, v) / max) * (W - L - R);
          return (
            <g key={s.key}>
              <text x={0} y={y0 + 16} fontSize="14" fontWeight="700" fill={INK}>{s.label}</text>
              {mode === "percentile" && [50].map((g) => (
                <g key={g}>
                  <line x1={X(g)} x2={X(g)} y1={y0 + head - 4} y2={y0 + panelH - 10} stroke={AXIS} strokeDasharray="3 3" />
                  <text x={X(g)} y={y0 + 16} fontSize="11" fill={INK2} textAnchor="middle">median</text>
                </g>
              ))}
              {rows.map((r, k) => {
                const v = r.values[s.key];
                const y = y0 + head + k * (rowH + gap);
                return (
                  <g key={r.player}>
                    <text x={L - 10} y={y + rowH / 2} fontSize="12.5" fill={INK2} textAnchor="end" dominantBaseline="middle">{nameOf(r.player)}</text>
                    <rect x={L} y={y} width={W - L - R} height={rowH} rx="4" fill="#F3F5F9" />
                    {v != null && (
                      <rect x={L} y={y} width={Math.max(4, X(v) - L)} height={rowH} rx="4" fill={SERIES[k]}>
                        <title>{`${r.player} · ${s.label}: ${fmt(v)}${mode === "percentile" ? "th percentile" : ""}`}</title>
                      </rect>
                    )}
                    <text x={v != null ? X(v) + 8 : L + 8} y={y + rowH / 2} fontSize="12.5" fontWeight="600" fill={INK} dominantBaseline="middle">
                      {v != null ? fmt(v) : "no data"}
                    </text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

/* ---------- Chart Studio: scatter of a position pool, chosen players coloured and named ---------- */
export function PoolScatter({ points, picked, pool, xLabel, yLabel }: {
  points: { player: string; squad: string; x: number; y: number }[];
  picked: string[]; pool: string; xLabel: string; yLabel: string;
}) {
  const [hi, setHi] = useState<{ player: string; squad: string; x: number; y: number } | null>(null);
  if (!points.length) return <p className="muted small">No players have both stats recorded.</p>;
  const W = 960, H = 460, L = 56, R = 24, T = 32, B = 48;
  const xs = points.map((p) => p.x), ys = points.map((p) => p.y);
  const xMax = Math.max(...xs) * 1.06 || 1, yMax = Math.max(...ys) * 1.06 || 1;
  const xMin = Math.min(0, ...xs), yMin = Math.min(0, ...ys);
  const X = (v: number) => L + ((v - xMin) / (xMax - xMin)) * (W - L - R);
  const Y = (v: number) => T + (1 - (v - yMin) / (yMax - yMin)) * (H - T - B);
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const f = (v: number) => (Math.abs(v) >= 10 ? v.toFixed(0) : v.toFixed(2));
  const chosen = picked.map((p) => points.find((q) => q.player === p)).filter((p): p is NonNullable<typeof p> => !!p);
  const tip = hi && { x: Math.min(X(hi.x) + 10, W - 230), y: Math.max(Y(hi.y) - 52, 4) };
  return (
    <figure style={{ margin: 0 }}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${yLabel} against ${xLabel}`} style={{ width: "100%", display: "block" }}>
        {ticks.map((t) => {
          const vx = xMin + t * (xMax - xMin), vy = yMin + t * (yMax - yMin);
          return (
            <g key={t}>
              <line x1={L} x2={W - R} y1={Y(vy)} y2={Y(vy)} stroke={GRID} />
              <text x={L - 8} y={Y(vy)} fontSize="11" fill={INK2} textAnchor="end" dominantBaseline="middle">{f(vy)}</text>
              <text x={X(vx)} y={H - B + 18} fontSize="11" fill={INK2} textAnchor="middle">{f(vx)}</text>
            </g>
          );
        })}
        <text x={W - R} y={H - 6} fontSize="11.5" fill={INK2} textAnchor="end">{xLabel} →</text>
        <text x={L} y={14} fontSize="11.5" fill={INK2}>↑ {yLabel}</text>
        {points.filter((p) => !picked.includes(p.player)).map((p) => (
          <circle key={p.player} cx={X(p.x)} cy={Y(p.y)} r="4" fill="#B7BDCB" fillOpacity="0.7"
                  onMouseEnter={() => setHi(p)} onMouseLeave={() => setHi(null)} />
        ))}
        {chosen.map((p) => {
          const k = picked.indexOf(p.player);
          const right = X(p.x) < W - 200;
          return (
            <g key={p.player}>
              <circle cx={X(p.x)} cy={Y(p.y)} r="8" fill={SERIES[k]} stroke="#fff" strokeWidth="2"
                      onMouseEnter={() => setHi(p)} onMouseLeave={() => setHi(null)} />
              <text x={X(p.x) + (right ? 13 : -13)} y={Y(p.y)} fontSize="13" fontWeight="700" fill={INK}
                    textAnchor={right ? "start" : "end"} dominantBaseline="middle" stroke="#fff" strokeWidth="4" paintOrder="stroke">{p.player}</text>
            </g>
          );
        })}
        {hi && tip && (
          <g pointerEvents="none">
            <rect x={tip.x} y={tip.y} width="220" height="46" rx="8" fill={INK} />
            <text x={tip.x + 10} y={tip.y + 19} fontSize="12.5" fontWeight="600" fill="#fff">{hi.player}</text>
            <text x={tip.x + 10} y={tip.y + 36} fontSize="11.5" fill="#C3CADB">{hi.squad} · {f(hi.x)} / {f(hi.y)}</text>
          </g>
        )}
      </svg>
      <figcaption className="small muted" style={{ marginTop: 6 }}>Grey dots: every other {pool} in the database. Hover any dot for the name.</figcaption>
    </figure>
  );
}

/* ---------- Chart Studio: one stat season by season ---------- */
export function SeasonLines({ series, statLabel }: { series: { player: string; points: { season: string; value: number | null }[] }[]; statLabel: string }) {
  const seasons = Array.from(new Set(series.flatMap((s) => s.points.map((p) => p.season)))).sort();
  if (seasons.length < 2) return <p className="muted small">Not enough seasons recorded to draw a line.</p>;
  const W = 960, H = 340, L = 52, R = 150, T = 20, B = 34;
  const vals = series.flatMap((s) => s.points.map((p) => p.value).filter((v): v is number => v != null));
  const max = Math.max(...vals, 0.01) * 1.1;
  const X = (s: string) => L + (seasons.indexOf(s) / (seasons.length - 1)) * (W - L - R);
  const Y = (v: number) => T + (1 - v / max) * (H - T - B);
  const ends = series.map((s, k) => {
    const last = [...s.points].reverse().find((p) => p.value != null);
    return { k, name: s.player, y: last ? Y(last.value!) : H - B };
  }).sort((a, b) => a.y - b.y);
  ends.forEach((e, i) => { if (i && e.y - ends[i - 1].y < 15) e.y = ends[i - 1].y + 15; });
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${statLabel} by season`} style={{ width: "100%", display: "block" }}>
      {[0, 0.25, 0.5, 0.75, 1].map((t) => (
        <g key={t}><line x1={L} x2={W - R} y1={Y(t * max)} y2={Y(t * max)} stroke={GRID} />
          <text x={L - 8} y={Y(t * max)} fontSize="11" fill={INK2} textAnchor="end" dominantBaseline="middle">{(t * max).toFixed(2)}</text></g>
      ))}
      {seasons.map((s) => <text key={s} x={X(s)} y={H - 10} fontSize="11" fill={INK2} textAnchor="middle">{s}</text>)}
      {series.map((s, k) => {
        const pts = s.points.filter((p) => p.value != null);
        return (
          <g key={s.player}>
            <polyline points={pts.map((p) => `${X(p.season)},${Y(p.value!)}`).join(" ")} fill="none" stroke={SERIES[k]} strokeWidth="2.5" strokeLinejoin="round" />
            {pts.map((p) => <circle key={p.season} cx={X(p.season)} cy={Y(p.value!)} r="5" fill={SERIES[k]} stroke="#fff" strokeWidth="2">
              <title>{`${s.player} · ${p.season}: ${p.value!.toFixed(2)}`}</title></circle>)}
          </g>
        );
      })}
      {ends.map((e) => (
        <text key={e.name} x={W - R + 10} y={e.y} fontSize="12" fontWeight="600" fill={INK} dominantBaseline="middle">
          <tspan fill={SERIES[e.k]}>● </tspan>{e.name.split(" ").slice(-1)[0]}
        </text>
      ))}
    </svg>
  );
}
