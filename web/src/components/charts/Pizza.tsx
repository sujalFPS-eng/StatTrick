import Frame, { legend, NoChart, T, type Mark } from "./Frame";
import { arcPath, polar, textWidth, wrapText } from "./geometry";
import { GROUP_ORDER, groupColor, useChart, type ChartProps } from "./shared";

export interface PizzaSlice { stat: string; label: string; group: string; pct: number | null; value?: number | null }
const PHONE: Record<string, string> = { Interceptions: "Intercepts", Clearances: "Clears", "Expected goals": "Exp. goals", "Expected assists": "Exp. assists" };      // long words cost radius on a small screen
/** Percentile wheel for one player: slice length = percentile. Give `basis` ("wingers") for the tooltips. */
export default function Pizza({ slices, name, basis, onPick, ...size }: { slices: PizzaSlice[]; name: string; basis?: string; onPick?: (stat: string) => void } & ChartProps) {
  const c = useChart(size), { W, theme: t } = c;
  if (slices.length < 3) return <NoChart>Too few recorded stats to draw this.</NoChart>;
  const rank = (g: string) => (GROUP_ORDER.indexOf(g) + 1 || 99);
  const s = [...slices].sort((a, b) => rank(a.group) - rank(b.group)), n = s.length;
  const groups = [...new Set(s.map((x) => x.group))];
  const lg = legend([...groups.map((g) => ({ label: g, color: groupColor(g, t) })), { label: "Middle player", color: t.axis, shape: "dash" as const }], W, t.ink2);
  const step = (2 * Math.PI) / n, ang = (i: number) => -Math.PI / 2 + (i + 0.5) * step;
  const edge = c.H ? 25 : 40;                                             // room for labels above and below
  const labels = s.map((x, i) => (W < 420 && !(c.H && Math.abs(Math.cos(ang(i))) < 0.3) ? wrapText(PHONE[x.label] ?? x.label, 60, 12, 500) : wrapText(x.label, 110, 12, 500)));
  // the largest radius at which every side label still fits
  const R = Math.min(c.fixed || W < 700 ? 170 : 210, c.H ? Math.max(70, (c.H - lg.h - 2 * edge) / 2) : 170, ...labels.map((l, i) => {
    const w = Math.max(...l.map((x) => textWidth(x, 12, 500))), cos = Math.abs(Math.cos(ang(i)));
    return cos < 0.12 ? 170 : (W / 2 - w - 2) / cos - 12;
  }));
  const r0 = R * 0.14, rv = (p: number) => r0 + (R - r0) * (p / 100) * c.grow;
  const cx = W / 2, cy = lg.h + R + edge, H = cy + R + (c.H ? edge : 38);
  const pill = c.H ? 23 : 28, near = Math.max(r0 + 12, (25 * n) / (2 * Math.PI));               // closer in, neighbouring pills would touch
  const marks: Mark[] = s.map((x, i) => {
    const [px, py] = polar(cx, cy, Math.max(near, rv(x.pct ?? 40) - 10), ang(i));
    return { x: px - pill / 2, y: py - 11, w: pill, h: 22, pick: x.stat, tip: { title: x.label, lines: x.pct === null ? undefined : [
      { label: basis ? `out of 100 ${basis} beaten` : "score out of 100", value: String(Math.round(x.pct)) }, ...(x.value != null ? [{ label: "per full match", value: x.value.toFixed(2) }] : [])],
      note: x.pct === null ? "Not recorded" : undefined } };
  });
  return (
    <Frame c={c} H={H} marks={marks} onPick={onPick} label={`${name}, scores out of 100${basis ? ` against ${basis}` : ""}: ${s.map((x) => `${x.label} ${x.pct ?? "not recorded"}`).join(", ")}`}>
      {(on) => (
        <>
          {lg.node}
          {s.map((x, i) => {
            const a0 = ang(i) - step / 2, a1 = ang(i) + step / 2;
            return (
              <g key={x.stat}>
                <path d={arcPath(cx, cy, r0, R, a0, a1)} fill={x.pct === null ? "none" : t.track} stroke={x.pct === null ? t.grid : t.surface} strokeWidth="2" />
                {x.pct !== null && <path d={arcPath(cx, cy, r0, Math.max(r0 + 3, rv(x.pct)), a0, a1)} fill={groupColor(x.group, t)} fillOpacity={on === null || on === i ? 1 : 0.45} stroke={t.surface} strokeWidth="2" />}
              </g>
            );
          })}
          <circle cx={cx} cy={cy} r={r0 + (R - r0) / 2} fill="none" stroke={t.axis} strokeWidth="1.5" strokeDasharray="6 4" />
          {s.map((x, i) => {
            const m = marks[i], [lx, ly] = polar(cx, cy, R + 12, ang(i)), cos = Math.cos(ang(i)), sin = Math.sin(ang(i));
            const l = labels[i], y0 = ly - ((l.length - 1) * 14) / 2 + (Math.abs(cos) < 0.6 ? Math.sign(sin) * (l.length * 6 + 1) : 0);
            return (
              <g key={x.stat}>
                {x.pct !== null && (
                  <g>
                    <rect x={m.x} y={m.y} width={pill} height="20" rx="10" fill={t.surface} />
                    <T x={m.x + pill / 2} y={m.y + 10} anchor="middle" weight={700} fill={t.ink}>{Math.round(x.pct * c.grow)}</T>
                  </g>
                )}
                {l.map((w, k) => <T key={k} x={lx} y={y0 + k * 14} anchor={Math.abs(cos) < 0.12 ? "middle" : cos > 0 ? "start" : "end"} weight={on === i ? 700 : 500} fill={x.pct === null ? t.axis : t.ink}>{w}</T>)}
              </g>
            );
          })}
        </>
      )}
    </Frame>
  );
}
