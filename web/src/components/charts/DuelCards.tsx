import Frame, { T } from "./Frame";
import { fitText } from "./geometry";
import { roomy, useChart, type ChartProps } from "./shared";

interface Side { name: string; note: string; value: string; win: boolean }
/** Two players and a hidden number each. The numbers show once `progress` passes 0.6, so a clip asks first and answers later. */
export default function DuelCards({ a, b, ...size }: ChartProps & { a: Side; b: Side }) {
  const c = useChart(size), { W, theme: t } = c, H = c.H ?? roomy(W, 420), gap = 40, h = (H - gap) / 2, open = c.grow >= 0.6, pop = Math.min(1, Math.max(0, (c.grow - 0.6) / 0.12));
  const big = Math.min(34, W / 11);
  return (
    <Frame c={c} H={H} label={`${a.name}: ${a.value}. ${b.name}: ${b.value}.`}>
      {() => (
        <>
          {[a, b].map((s, i) => {
            const y = i * (h + gap), mid = y + h / 2, lit = open && s.win, ink = lit ? "#FFFFFF" : t.ink;
            return (
              <g key={i} opacity={open && !s.win ? 1 - 0.45 * pop : 1}>
                <rect x={0} y={y} width={W} height={h} rx={22} fill={lit ? t.series[0] : t.grid} />
                <T x={W / 2} y={mid - big * 0.95} anchor="middle" size={big} weight={700} fill={ink}>{fitText(s.name, W - 30, big, 700)}</T>
                <T x={W / 2} y={mid - 4} anchor="middle" size={15} fill={lit ? "#FFFFFF" : t.ink2}>{s.note}</T>
                <T x={W / 2} y={mid + big * 1.1} anchor="middle" size={big} weight={700} fill={ink}>{open ? s.value : "?"}</T>
              </g>
            );
          })}
          <circle cx={W / 2} cy={H / 2} r={26} fill={t.series[1]} />
          <T x={W / 2} y={H / 2} anchor="middle" size={17} weight={700} fill="#0E1424">or</T>
        </>
      )}
    </Frame>
  );
}
