import Frame, { T, type Mark } from "./Frame";
import { linear, textWidth } from "./geometry";
import { useChart, type ChartProps } from "./shared";

/**
 * Where one unit sits between the average club and its target. Positions are standard deviations from the
 * average (0); the printed numbers are the real per-game values.
 */
export default function RangeDots({ club, clubZ, targetZ, clubValue, average, format = (v) => v.toFixed(2), ...size }: { club: string; clubZ: number; targetZ: number; clubValue: number; average: number; format?: (v: number) => string } & ChartProps) {
  const c = useChart(size), { W, theme: t } = c, reach = Math.max(2, Math.abs(clubZ), Math.abs(targetZ)) * 1.1, X = linear(-reach, reach, 12, W - 12), y = 44;
  const short = clubZ < targetZ, col = short ? t.over : t.under;
  const hasTarget = Math.abs(targetZ) > 0.05;
  const mid = (x: number, s: string, size_ = 12) => { const w = textWidth(s, size_, 600) / 2; return Math.min(Math.max(x, w), W - w); };
  const top = `${club} ${format(clubValue)}`, avg = `Average club ${format(average)}`;
  // under the line: the average, and the target beside it when there's room, else a row lower
  const tx = mid(X(targetZ), "Target"), ax = mid(X(0), avg), clash = Math.abs(tx - ax) < (textWidth("Target", 12, 600) + textWidth(avg, 12, 600)) / 2 + 10;
  const marks: Mark[] = [{ x: X(clubZ), y: y - 8, h: 16, tip: { title: club, lines: [{ label: "a game each", value: format(clubValue) }, { label: "average club", value: format(average) }], note: `${Math.abs(clubZ - targetZ).toFixed(1)} standard deviations ${short ? "below" : "above"} target` } }];
  return (
    <Frame c={c} H={hasTarget && clash ? 92 : 76} marks={marks} label={`${top}. ${avg}. ${short ? "Below" : "Above"} target.`}>
      {() => (
        <>
          <line x1={0} x2={W} y1={y} y2={y} stroke={t.grid} strokeWidth="6" strokeLinecap="round" />
          <line x1={X(targetZ)} x2={X(targetZ) + (X(clubZ) - X(targetZ)) * c.grow} y1={y} y2={y} stroke={col} strokeWidth="6" />
          <line x1={X(0)} x2={X(0)} y1={y - 9} y2={y + 9} stroke={t.ink} strokeWidth="2" />
          {hasTarget && <circle cx={X(targetZ)} cy={y} r="6" fill={t.surface} stroke={t.ink} strokeWidth="2" />}
          <circle cx={X(targetZ) + (X(clubZ) - X(targetZ)) * c.grow} cy={y} r="8" fill={col} stroke={t.surface} strokeWidth="2" />
          <T x={mid(X(clubZ), top, 14)} y={16} anchor="middle" size={14} weight={700} fill={t.ink}>{top}</T>
          <T x={ax} y={y + 22} anchor="middle" fill={t.ink2}>{avg}</T>
          {hasTarget && <T x={tx} y={y + (clash ? 38 : 22)} anchor="middle" weight={600} fill={t.ink2}>Target</T>}
        </>
      )}
    </Frame>
  );
}
