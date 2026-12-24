import Frame, { T, type Mark } from "./Frame";
import { fitText, linear, textWidth } from "./geometry";
import { roomy, useChart, type ChartProps } from "./shared";

export interface Spell { from: string; to: string; games: number; goals: number }
interface Props extends ChartProps {
  spells: Spell[];
  /** Club names; null draws a question mark. Left out: numbers. */
  clubs?: (string | null)[];
  /** Whose career it is; "Mystery player" while it's a secret. */
  name: string;
}
/** "2002-07" or "2002" as a number of years. A year alone stands for its middle, when most moves happen. */
const at = (d: string) => Number(d.slice(0, 4)) + (d.length > 4 ? (Number(d.slice(5, 7)) - 1) / 12 : 0.5);
const n = (k: number, one: string) => `${k} ${one}${k === 1 ? "" : "s"}`;

/** A career without market prices: one row per spell at a club, as long as it lasted, with games and goals. */
export default function CareerSpells({ spells, clubs, name, ...size }: Props) {
  const c = useChart(size), { W, theme: t } = c, phone = W < 560, N = spells.length, B = 26, H = c.H ?? Math.max(phone ? 200 : roomy(W, 230), N * (phone ? 32 : 36) + B + 6);
  const row = (H - B) / N, bar = Math.min(24, row * 0.66), L = clubs ? (phone ? 104 : 160) : 34, note = (s: Spell) => `${n(s.games, "game")}, ${n(s.goals, "goal")}`;
  const R = Math.max(...spells.map((s) => textWidth(note(s), 12, 600))) + 12;
  const t0 = Math.floor(Math.min(...spells.map((s) => at(s.from)))), t1 = Math.ceil(Math.max(...spells.map((s) => at(s.to)))), X = linear(t0, t1, L, W - R);
  const every = [1, 2, 5, 10].find((k) => ((W - R - L) / (t1 - t0)) * k >= 40) ?? 20, years = Array.from({ length: t1 - t0 + 1 }, (_, i) => t0 + i).filter((y) => y % every === 0);
  const label = (i: number) => (clubs ? clubs[i] ?? "?" : String(i + 1)), when = (s: Spell) => (s.from.slice(0, 4) === s.to.slice(0, 4) ? s.from.slice(0, 4) : `${s.from.slice(0, 4)} to ${s.to.slice(0, 4)}`);
  const rows = spells.map((s, i) => ({ s, x: X(at(s.from)), w: Math.max(6, X(at(s.to)) - X(at(s.from))), y: row * i + row / 2 }));
  const marks: Mark[] = rows.map(({ s, x, w, y }, i) => ({ x: x + w / 2, y: y - bar / 2, tip: { title: clubs ? clubs[i] ?? "Hidden club" : `Club ${i + 1} of ${N}`, lines: [{ label: "", value: note(s) }], note: when(s) } }));
  return (
    <Frame c={c} H={H} marks={marks} label={`${name}'s career. ${spells.map((s, i) => `${clubs ? clubs[i] ?? "hidden club" : `Club ${i + 1}`}, ${when(s)}: ${note(s)}`).join(". ")}`}>
      {(on) => (
        <>
          {years.map((y) => <g key={y}><line x1={X(y)} x2={X(y)} y1={0} y2={H - B} stroke={t.grid} /><T x={X(y)} y={H - 10} anchor="middle" fill={t.ink2}>{y}</T></g>)}
          {rows.map(({ s, x, w, y }, i) => {
            const hidden = !!clubs && clubs[i] === null, shown = Math.min(1, Math.max(0, c.grow * N - i));
            return (
              <g key={i} opacity={shown ? 1 : 0}>
                <T x={0} y={y} weight={600} fill={hidden ? t.over : t.ink}>{fitText(label(i), L - 10, 12, 600)}</T>
                <rect x={x} y={y - bar / 2} width={w * shown} height={bar} rx={5} fill={hidden ? t.series[1] : t.series[0]} opacity={on === null || on === i ? 1 : 0.5} />
                <T x={W} y={y} anchor="end" weight={600} fill={t.ink2}>{note(s)}</T>
              </g>
            );
          })}
        </>
      )}
    </Frame>
  );
}
