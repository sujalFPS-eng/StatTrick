/* The old chart names, drawn by the new charts, so pages work until they are rebuilt. Use the new ones in new code and delete this file when nothing imports it. */
import { eur } from "../../lib/format";
import { eurTick } from "./axes";
import LabelledScatter from "./LabelledScatter";
import { LIGHT } from "./shared";
import ValueLines from "./ValueLines";

export function ValueLine({ points, forecast }: { points: { date: string; value_m: number | null }[]; forecast?: { date: string; mid: number; low?: number | null; high?: number | null } | null }) {
  return <ValueLines series={[{ name: "Market value", points: points.filter((p) => p.value_m !== null).map((p) => ({ x: p.date, y: p.value_m })),
    forecast: forecast && { x: forecast.date, y: forecast.mid, low: forecast.low, high: forecast.high } }]} tipFormat={eur} ariaLabel="Market value over time with 12-month forecast" />;
}

export interface Dot { name: string; x: number; y: number; group: -1 | 0 | 1; sub?: string }
export function ValueScatter({ dots, onPick }: { dots: Dot[]; onPick?: (name: string) => void }) {
  return <LabelledScatter points={dots.map((d) => ({ name: d.name, sub: d.sub, x: d.x, y: d.y, tone: d.group === 1 ? "under" as const : d.group === -1 ? "over" as const : "fair" as const }))} onPick={onPick}
    xLabel="Model price" yLabel="Market price" xFormat={eurTick} yFormat={eurTick} diagonal="Fair price" sides={["Overpriced", "Underpriced"]}
    toneLabels={{ under: "Priced below fair range", fair: "Inside it", over: "Priced above fair range" }} />;
}

export function PoolScatter({ points, picked, pool, xLabel, yLabel }: { points: { player: string; squad: string; x: number; y: number }[]; picked: string[]; pool: string; xLabel: string; yLabel: string }) {
  return (
    <>
      <LabelledScatter points={points.map((p) => ({ name: p.player, sub: p.squad, x: p.x, y: p.y }))} picked={picked} xLabel={xLabel} yLabel={yLabel} />
      <p className="small muted" style={{ margin: "6px 0 0" }}>Grey dots: every other {pool} in the database.</p>
    </>
  );
}

export function SeasonLines({ series, statLabel }: { series: { player: string; points: { season: string; value: number | null }[] }[]; statLabel: string }) {
  return <ValueLines kind="steps" series={series.map((s) => ({ name: s.player, points: s.points.map((p) => ({ x: p.season, y: p.value })) }))} yLabel={statLabel} yFormat={(v) => String(+v.toFixed(2))} tipFormat={(v) => v.toFixed(2)} />;
}

/** Race Score week by week: the four leaders. */
export function RaceTrend({ series }: { series: { name: string; points: { date: string; score: number }[] }[] }) {
  if (new Set(series.flatMap((s) => s.points.map((p) => p.date))).size < 2) return <p className="muted small">The week-by-week chart appears after a second weekly update.</p>;
  return <ValueLines series={series.slice(0, 4).map((s) => ({ name: s.name, points: s.points.map((p) => ({ x: p.date, y: p.score })) }))} yLabel="Race Score" yFormat={(v) => String(+v.toFixed(1))} tipFormat={(v) => v.toFixed(1)} zero={false} />;
}

/** Fair range: where the market price sits against the model's range. */
export function BandBar({ low, high, market }: { low: number; high: number; market: number }) {
  const lo = Math.min(low, market) * 0.85, hiV = Math.max(high, market) * 1.1, pos = (v: number) => `${((v - lo) / (hiV - lo || 1)) * 100}%`;
  return (
    <div>
      <div className="band" role="img" aria-label={`Fair range ${eur(low)} to ${eur(high)}; market price ${eur(market)}`}>
        <div className="fill" style={{ left: pos(low), width: `calc(${pos(high)} - ${pos(low)})` }} />
        <div className="dot" style={{ left: pos(market) }} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, color: LIGHT.ink2, marginTop: 6 }}>
        <span>Fair range {eur(low)} – {eur(high)}</span><span>● Market {eur(market)}</span>
      </div>
    </div>
  );
}
