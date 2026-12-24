import { segments } from "./geometry";
import { FONT, LIGHT } from "./shared";

/** Tiny unlabelled trend for a table header. Blanks break the line. */
export default function Sparkline({ values, label, width = 64, height = 20, color = LIGHT.series[0] }: { values: (number | null)[]; label: string; width?: number; height?: number; color?: string }) {
  const nums = values.filter((v): v is number => v !== null);
  if (nums.length < 2) return null;
  const max = Math.max(...nums), min = Math.min(0, ...nums), X = (i: number) => 4 + (i / (values.length - 1)) * (width - 8), Y = (v: number) => height - 4 - ((v - min) / (max - min || 1)) * (height - 8);
  const last = values.reduce<number>((l, v, i) => (v === null ? l : i), 0);
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label} fontFamily={FONT} style={{ display: "block" }}>
      {segments(values.map((v, i) => ({ v, i })), (p) => p.v !== null).map((s) => (s.length > 1
        ? <polyline key={s[0].i} points={s.map((p) => `${X(p.i)},${Y(p.v!)}`).join(" ")} fill="none" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
        : <circle key={s[0].i} cx={X(s[0].i)} cy={Y(s[0].v!)} r="1.5" fill={color} />))}
      <circle cx={X(last)} cy={Y(values[last]!)} r="2.5" fill={color} />
    </svg>
  );
}
