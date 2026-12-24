import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { axis, eurTick, Grid, leftMargin, numTick, type Format } from "./axes";
import { lower, fitName, median, placeLabels, textWidth } from "./geometry";
import { useChart, type ChartProps, roomy } from "./shared";

export interface Bubble { name: string; sub?: string; x: number; y: number; size: number; flag?: boolean }
interface Props extends ChartProps {
  points: Bubble[]; xLabel: string; yLabel: string; sizeLabel?: string;
  /** Where the dashed split lines go; the medians when left out. */
  mid?: { x: number; y: number };
  /** Legend for flagged (blue) bubbles; the rest are grey. */
  flagLabel?: string; restLabel?: string; corner?: string; labels?: number;
  xFormat?: Format; yFormat?: Format; sizeFormat?: Format; onPick?: (name: string) => void;
}
/** Two measures and a size, split into quadrants at the middle player. Names the highest few. */
export default function BubbleMap({ points, xLabel, yLabel, sizeLabel = "Price", mid, flagLabel, restLabel = "Not forecast to rise", corner, labels = 6, xFormat = numTick, yFormat = numTick, sizeFormat = eurTick, onPick, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c;
  if (!points.length) return <NoChart>No players to draw.</NoChart>;
  const phone = W < 560, cap = Math.max(...points.map((p) => p.size), 1e-9), rad = (v: number) => 5 + (phone ? 13 : 17) * Math.sqrt(Math.max(0, v) / cap);
  const lg = legend([...(flagLabel ? [{ label: flagLabel, color: t.under, shape: "dot" as const }, { label: restLabel, color: t.context, shape: "dot" as const }] : []), { label: "Middle player", color: t.axis, shape: "dash" as const }], phone ? W : W - 190, t.ink2);
  // size key: three round sizes, top right (own row on phones)
  const nice = [cap, cap / 4, cap / 20].map((v) => { const m = 10 ** Math.floor(Math.log10(v)); return ([5, 2, 1].find((k) => k * m <= v) ?? 1) * m; }).filter((v, i, a) => a.indexOf(v) === i).reverse();
  const keyH = phone ? 40 : 0, top = Math.max(lg.h, 28) + keyH + 26;
  const H = c.H ?? (phone ? 380 : roomy(W, 440)) + (phone ? keyH : 0), B = 44;
  const ax = axis(points.map((p) => p.x), phone ? 4 : 7), ay = axis(points.map((p) => p.y), 5);
  const L = leftMargin(ay, yFormat), box = { l: L, r: W - 14, t: top, b: H - B };
  const X = ax.scale(L + 14, W - 26), Y = ay.scale(H - B - 10, top + 12);
  const mx = mid?.x ?? median(points.map((p) => p.x)), my = mid?.y ?? median(points.map((p) => p.y));
  const s = [...points].sort((a, b) => b.size - a.size);                         // big ones first, so small ones stay on top
  const best = [...s].sort((a, b) => b.y - a.y);
  const placed = placeLabels(best.map((p, i) => ({ x: X(p.x), y: Y(p.y), r: rad(p.size), text: i < labels ? fitName(p.name, 150, 12, 600) : undefined })), { x: L, y: top, w: W - L, h: H - B - top }, 12, 600,
    corner ? [{ x: L + 4, y: top, w: textWidth(corner) + 12, h: 18 }] : []);
  const marks: Mark[] = best.map((p) => ({ x: X(p.x), y: Y(p.y), pick: p.name, tip: { title: p.name, note: p.sub, lines: [
    { label: lower(yLabel), value: yFormat(p.y) }, { label: lower(xLabel), value: xFormat(p.x) }, { label: lower(sizeLabel), value: sizeFormat(p.size) }] } }));
  let kx = phone ? textWidth(`${sizeLabel}:`, 12, 500) + 8 : W;
  const keys = (phone ? nice : [...nice].reverse()).map((v) => {
    const r = rad(v), cw = 2 * r + 5 + textWidth(sizeFormat(v)) + 12, x = phone ? kx : kx - cw;
    kx += phone ? cw : -cw;
    return { v, r, x };
  });
  return (
    <Frame c={c} H={H} marks={marks} onPick={onPick} label={`${yLabel} against ${lower(xLabel)} for ${points.length} players. Highest: ${best.slice(0, 3).map((p) => p.name).join(", ")}.`}>
      {(on) => (
        <>
          {lg.node}
          <g>
            {phone && <T x={0} y={lg.h + 18} weight={500} fill={t.ink2}>{`${sizeLabel}:`}</T>}
            {keys.map(({ v, r, x }) => { const y = phone ? lg.h + 18 : 20; return <g key={v}><circle cx={x + r} cy={y} r={r} fill="none" stroke={t.axis} /><T x={x + 2 * r + 5} y={y} fill={t.ink2}>{sizeFormat(v)}</T></g>; })}
            {!phone && <T x={kx - 6} y={20} anchor="end" weight={500} fill={t.ink2}>{`${sizeLabel}:`}</T>}
          </g>
          <Grid t={t} x={ax} y={ay} X={X} Y={Y} fx={xFormat} fy={yFormat} box={box} xLabel={xLabel} yLabel={yLabel} />
          <line x1={X(mx)} x2={X(mx)} y1={box.t} y2={box.b} stroke={t.axis} strokeWidth="1.5" strokeDasharray="6 4" />
          <line x1={box.l} x2={box.r} y1={Y(my)} y2={Y(my)} stroke={t.axis} strokeWidth="1.5" strokeDasharray="6 4" />
          {s.map((p) => {
            const hi = on !== null && best[on] === p;
            return <circle key={p.name} cx={X(p.x)} cy={Y(p.y)} r={(rad(p.size) + (hi ? 2 : 0)) * Math.max(0.01, c.grow)} fill={p.flag ? t.under : t.context} fillOpacity={hi ? 1 : 0.75} stroke={t.surface} strokeWidth="2" />;
          })}
          {corner && <T x={L + 6} y={top + 9} weight={600} fill={t.ink2} halo={t.surface}>{corner}</T>}
          {placed.map((l) => <T key={l.i} x={l.x} y={l.y} anchor={l.anchor} weight={600} fill={t.ink} halo={t.surface}>{l.text}</T>)}
        </>
      )}
    </Frame>
  );
}
