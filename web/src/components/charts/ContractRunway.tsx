import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { barPath, fitName, linear, textWidth } from "./geometry";
import { useChart, type ChartProps } from "./shared";

export interface ContractRow { name: string; years: number; age?: number | null }
/** Years left per player, soonest first. The page decides whether enough contracts are known to draw it. */
export default function ContractRunway({ rows, onPick, ...size }: { rows: ContractRow[]; onPick?: (name: string) => void } & ChartProps) {
  const c = useChart(size), { W, theme: t } = c;
  if (!rows.length) return <NoChart>No contract dates known.</NoChart>;
  const s = [...rows].sort((a, b) => a.years - b.years), max = Math.max(1, Math.ceil(Math.max(...s.map((r) => r.years)))), rowH = 26;
  const L = Math.min(W * 0.4, Math.max(...s.map((r) => textWidth(r.name, 13, 500))) + 14), X = linear(0, max, L, W - 56);
  const lg = legend([...(s[0].years <= 1 ? [{ label: "Ends within a year", color: t.over }] : []), ...(s[s.length - 1].years > 1 ? [{ label: "More than a year", color: t.underTint }] : [])], W, t.ink2);
  const y0 = lg.h, y1 = y0 + s.length * rowH, left = (y: number) => `${y.toFixed(1)} yrs`;
  const marks: Mark[] = s.map((r, i) => ({ x: 0, y: y0 + i * rowH, w: W, h: rowH, pick: r.name, tip: { title: r.name, lines: [{ label: "left on contract", value: left(r.years) }, ...(r.age != null ? [{ label: "years old", value: `${Math.floor(r.age)}` }] : [])] } }));
  return (
    <Frame c={c} H={y1 + 22} marks={marks} onPick={onPick} label={`Contract years left: ${s.map((r) => `${r.name} ${r.years.toFixed(1)}`).join(", ")}`}>
      {(on) => (
        <>
          {lg.node}
          {Array.from({ length: max + 1 }, (_, y) => <g key={y}><line x1={X(y)} x2={X(y)} y1={y0} y2={y1} stroke={t.grid} /><T x={X(y)} y={y1 + 12} anchor="middle" fill={t.ink2}>{y === 0 ? "Now" : y === 1 ? "1 yr" : y}</T></g>)}
          {s.map((r, i) => {
            const y = y0 + i * rowH + rowH / 2, x1 = X(Math.max(r.years, 0.05) * c.grow);
            return (
              <g key={r.name}>
                {on === i && <rect x={0} y={y - rowH / 2} width={W} height={rowH} rx="6" fill={t.soft} fillOpacity="0.4" />}
                <T x={0} y={y} size={13} weight={500} fill={t.ink}>{fitName(r.name, L - 10, 13, 500)}</T>
                <path d={barPath(L, x1, y - 6, 12)} fill={r.years <= 1 ? t.over : t.underTint} />
                <T x={x1 + 7} y={y} weight={600} fill={t.ink} halo={t.surface}>{left(r.years)}</T>
              </g>
            );
          })}
        </>
      )}
    </Frame>
  );
}
