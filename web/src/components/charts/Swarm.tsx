import { useMemo } from "react";
import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { axis, Grid, numTick, type Format } from "./axes";
import { lower, fitText, median, packSwarm, textWidth } from "./geometry";
import { useChart, type ChartProps } from "./shared";

export interface SwarmPoint { player: string; squad?: string; x: number; row?: string; size?: number | null; note?: string }
interface Props extends ChartProps {
  points: SwarmPoint[]; picked?: string[]; xLabel: string;
  /** One lane per name (points carry `row`): the squad-age strip. */
  rows?: string[];
  /** Shaded range on the axis, e.g. peak years. */
  band?: { from: number; to: number; label: string };
  xFormat?: Format; tipFormat?: Format; sizeLabel?: string; sizeFormat?: Format; medianLabel?: string;
  onPick?: (player: string) => void;
}
/** Every player as a dot on one scale; the picked ones coloured and named. */
export default function Swarm({ points, picked = [], xLabel, rows, band, xFormat = numTick, tipFormat = (v) => v.toFixed(2), sizeLabel, sizeFormat, medianLabel = "Middle player", onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  const lanes = rows ?? [""], sizes = points.map((p) => p.size ?? 0), top = Math.max(0, ...sizes);
  const L = rows ? Math.min(110, Math.max(...lanes.map((r) => textWidth(r, 13, 600))) + 14) : 12, R = 16;
  const ax = axis(points.length ? [...points.map((p) => p.x), ...(band ? [band.from, band.to] : [])] : [0, 1], W < 480 ? 4 : 6);
  const X = ax.scale(L, W - R);
  const pickedPts = picked.map((n) => points.find((p) => p.player === n)).filter((p): p is SwarmPoint => !!p);
  const maxH = rows ? 90 : c.fixed && c.H ? Math.max(120, c.H - 150) : 200;

  const laid = useMemo(() => lanes.map((lane) => {
    const pts = points.filter((p) => !rows || p.row === lane);
    // shrink the dots until the pile fits; if it still doesn't, squeeze it
    for (const r of top > 0 ? [0] : points.length < 40 ? (c.fixed ? [10, 7, 4, 2.5] : [8, 6, 4, 2.5]) : [4, 3, 2.5]) {
      const rs = pts.map((p) => (picked.includes(p.player) ? Math.max(8, r) : r || 4 + 8 * Math.sqrt((p.size ?? 0) / top)));
      const ys = packSwarm(pts.map((p) => X(p.x)), rs), h = pts.length ? Math.max(...ys.map((y, i) => Math.abs(y) + rs[i])) * 2 : 0;
      if (h <= maxH || r === 2.5 || r === 0) return { pts, rs, ys: h > maxH ? ys.map((y) => (y * maxH) / h) : ys, h: Math.min(h, maxH) };
    }
    return { pts, rs: [], ys: [], h: 0 };
  }), [points, picked.join("|"), W, ax.lo, ax.hi]);             // eslint-disable-line react-hooks/exhaustive-deps

  if (points.length < 2) return <NoChart>Not enough players have this stat recorded.</NoChart>;
  const lg = legend([...(rows ? [] : [...pickedPts.map((p) => ({ label: p.player, color: t.series[picked.indexOf(p.player)], shape: "dot" as const })), { label: medianLabel, color: t.axis, shape: "dash" as const }]),
    ...(top > 0 && sizeLabel ? [{ label: `Bigger dot = higher ${sizeLabel}`, color: rows ? t.series[0] : t.context, shape: "dot" as const }] : [])], W, t.ink2);
  // picked names sit in rows above the pile, each with a line down to its dot
  const tags = [...pickedPts].sort((a, b) => a.x - b.x).map((p) => ({ p, k: picked.indexOf(p.player), text: `${p.player} ${tipFormat(p.x)}`, x: 0, w: 0, row: 0, side: false }));
  tags.forEach((g) => { g.text = fitText(g.text, W - 20, 13, 700); g.w = textWidth(g.text, 13, 700); g.x = Math.min(Math.max(X(g.p.x) - g.w / 2, 2), W - g.w - 2); });
  if (tags.some((g, i) => i > 0 && g.x < tags[i - 1].x + tags[i - 1].w + 12)) {
    // too close for one row: stairs, with every name on the same side of its line so no line crosses a name
    const left = tags.every((g) => X(g.p.x) - 6 - g.w >= 0);
    tags.forEach((g, i) => { g.x = left ? X(g.p.x) - 6 - g.w : Math.min(X(g.p.x) + 6, W - g.w); g.row = left ? tags.length - 1 - i : i; g.side = true; });
  }
  const tagRows = Math.max(0, ...tags.map((g) => g.row + 1)), tagH = tagRows * 20 + (tagRows ? 10 : 0), y0 = lg.h + tagH + (band ? 22 : 6);
  const laneH = laid.map((l) => Math.max(rows ? 44 : 60, l.h + 14));
  const mid = laneH.map((h, i) => y0 + laneH.slice(0, i).reduce((a, b) => a + b, 0) + h / 2), y1 = y0 + laneH.reduce((a, b) => a + b, 0);
  const med = median(points.map((p) => p.x));
  const dots = laid.flatMap((l, li) => l.pts.map((p, i) => ({ p, x: X(p.x), y: mid[li] + l.ys[i], r: l.rs[i], k: picked.indexOf(p.player) }))).sort((a, b) => (a.k >= 0 ? 1 : 0) - (b.k >= 0 ? 1 : 0) || a.p.x - b.p.x);
  const marks: Mark[] = dots.map((d) => ({ x: d.x, y: d.y - 1, pick: d.p.player, tip: { title: d.p.player, note: d.p.note ?? d.p.squad,
    lines: [{ label: lower(xLabel), value: tipFormat(d.p.x) }, ...(sizeLabel && d.p.size != null ? [{ label: sizeLabel, value: (sizeFormat ?? numTick)(d.p.size) }] : [])] } }));
  return (
    <Frame c={c} H={y1 + 42} marks={marks} onPick={onPick} label={`${xLabel} for ${points.length} players${pickedPts.length ? `: ${pickedPts.map((p) => `${p.player} ${tipFormat(p.x)}`).join(", ")}` : ""}. Middle player ${tipFormat(med)}.`}>
      {(on) => (
        <>
          {lg.node}
          {band && <g><rect x={X(band.from)} y={y0} width={X(band.to) - X(band.from)} height={y1 - y0} fill={t.soft} fillOpacity="0.55" /><T x={(X(band.from) + X(band.to)) / 2} y={y0 - 10} anchor="middle" weight={600} fill={t.ink2}>{band.label}</T></g>}
          <Grid t={t} x={ax} X={X} Y={() => 0} fx={xFormat} box={{ l: L, r: W - R, t: y0, b: y1 }} xLabel={xLabel} />
          {rows?.map((r, i) => <g key={r}><T x={0} y={mid[i]} size={13} weight={600} fill={t.ink}>{fitText(r, L - 8, 13, 600)}</T>{i > 0 && <line x1={0} x2={W - R} y1={mid[i] - laneH[i] / 2} y2={mid[i] - laneH[i] / 2} stroke={t.grid} />}</g>)}
          {!rows && <line x1={X(med)} x2={X(med)} y1={y0} y2={y1} stroke={t.axis} strokeWidth="1.5" strokeDasharray="6 4" />}
          {tags.map((g) => { const d = dots.find((q) => q.p === g.p)!; const y = lg.h + g.row * 20 + 9; return <line key={g.p.player} x1={d.x} x2={d.x} y1={g.side ? y - 7 : y + 9} y2={d.y} stroke={t.series[g.k]} strokeWidth="1.5" opacity={c.reveal < 1 ? c.reveal : undefined} />; })}
          {dots.map((d, i) => (
            <circle key={d.p.player} cx={d.x} cy={d.y} r={(d.r + (on === i ? 2 : 0)) * (d.k >= 0 ? 1 : Math.max(0.01, c.grow))} fill={d.k >= 0 ? t.series[d.k] : on === i ? t.ink2 : rows ? t.series[0] : t.context}
                    fillOpacity={rows && d.k < 0 ? 0.75 : 1} stroke={t.surface} strokeWidth={d.k >= 0 || rows ? 2 : 0.5} />
          ))}
          {tags.map((g) => <T key={g.p.player} x={g.x} y={lg.h + g.row * 20 + 9} size={13} weight={700} fill={t.ink} halo={t.surface} o={c.reveal}>{g.text}</T>)}
        </>
      )}
    </Frame>
  );
}
