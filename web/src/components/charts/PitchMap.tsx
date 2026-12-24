import { useId } from "react";
import Frame, { T, type Mark } from "./Frame";
import { eurTick, numTick, type Format } from "./axes";
import { fitText, surname, textWidth } from "./geometry";
import { DARK_TEXT, divergingFill, PITCH_SLOTS, SLOT_ALIAS, useChart, type Chart, type ChartProps, type ChartTheme } from "./shared";

export interface PitchPlayer { name: string; value: number | null; slot: string; sub?: string }
/** score: mean SDs above target (negative = short); null = not enough minutes. */
export interface PitchZone { key: "GK" | "DEF" | "MID" | "ATT"; label: string; score: number | null; detail?: string }
type Props = ChartProps & (
  | { mode: "squad"; players: PitchPlayer[]; format?: Format; onPick?: (name: string) => void }
  | { mode: "units"; zones: PitchZone[]; selected?: string | null; onPick?: (key: string) => void });

const ZONES = { GK: [0, 16.5], DEF: [16.5, 46], MID: [46, 74], ATT: [74, 105] } as const;
export const zoneWord = (s: number) => (s >= 0.25 ? "Strong ▲" : s <= -0.25 ? "Short ▼" : "On target");

function Lines({ P, land, t }: { P: (along: number, across: number) => [number, number]; land: boolean; t: ChartTheme }) {
  const box = (a0: number, c0: number, a1: number, c1: number) => {
    const [x0, y0] = P(a0, c0), [x1, y1] = P(a1, c1);
    return <rect x={Math.min(x0, x1)} y={Math.min(y0, y1)} width={Math.abs(x1 - x0)} height={Math.abs(y1 - y0)} />;
  };
  const [cx, cy] = P(52.5, 34), [ex, ey] = P(52.5 + 9.15, 34 + 9.15), [h0x, h0y] = P(52.5, 0), [h1x, h1y] = P(52.5, 68);
  return (
    <g fill="none" stroke={t.pitchLine} strokeWidth="1.5">
      {box(0, 0, 105, 68)}{box(0, 13.84, 16.5, 54.16)}{box(88.5, 13.84, 105, 54.16)}{box(0, 24.84, 5.5, 43.16)}{box(99.5, 24.84, 105, 43.16)}
      <line x1={h0x} y1={h0y} x2={h1x} y2={h1y} /><ellipse cx={cx} cy={cy} rx={Math.abs(land ? ex - cx : ex - cx)} ry={Math.abs(ey - cy)} />
    </g>
  );
}

/** A pitch, upright on phones and lying down (attack to the right) from 700px. Squad: names by position. Units: four zones coloured against target. */
export default function PitchMap(props: Props) {
  const c = useChart(props), { W, theme: t } = c, hatch = useId();
  const land = W >= 700, PW = land ? Math.min(W, c.fixed ? 800 : 960) : Math.min(W, 440), PH = c.H ?? (land ? (PW * 68) / 105 : (PW * 105) / 68), ox = (W - PW) / 2 + 1, w = PW - 2, h = PH - 2;
  const P = (along: number, across: number): [number, number] => (land ? [ox + (along / 105) * w, 1 + (across / 68) * h] : [ox + (across / 68) * w, 1 + (1 - along / 105) * h]);
  const pitch = <><rect x={ox} y={1} width={w} height={h} rx="3" fill={t.pitch} /></>;

  if (props.mode === "units") {
    const zones = props.zones.map((z) => {
      const [a0, a1] = ZONES[z.key], [x0, y0] = P(a0, 0), [x1, y1] = P(a1, 68);
      return { z, x: Math.min(x0, x1), y: Math.min(y0, y1), w: Math.abs(x1 - x0), h: Math.abs(y1 - y0) };
    });
    const marks: Mark[] = zones.map(({ z, ...b }) => ({ ...b, pick: z.key, tip: { title: z.label, note: z.detail, lines: z.score === null ? [{ label: "", value: "Not enough minutes" }] : [{ label: "standard deviations against target, on average", value: `${z.score > 0 ? "+" : ""}${numTick(z.score)}` }] } }));
    return (
      <Frame c={c} H={PH} marks={marks} onPick={props.onPick} label={`Units against target: ${props.zones.map((z) => `${z.label} ${z.score === null ? "not enough minutes" : zoneWord(z.score).slice(0, -2)}`).join(", ")}`}>
        {(on) => (
          <>
            <defs><pattern id={hatch} width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" fill={t.pitch} /><line x1="0" x2="0" y1="0" y2="8" stroke={t.pitchLine} strokeWidth="3" /></pattern></defs>
            {pitch}
            {zones.map(({ z, ...b }, i) => {
              const f = z.score === null ? { fill: `url(#${hatch})`, ink: t.ink } : divergingFill(z.score, t), sel = props.selected === z.key;
              return <rect key={z.key} x={b.x + 1.5} y={b.y + 1.5} width={b.w - 3} height={b.h - 3} rx="8" fill={f.fill} fillOpacity={z.score === null ? 1 : 0.92} stroke={sel || on === i ? t.ink : "none"} strokeWidth={sel ? 3 : 2} />;
            })}
            <g opacity="0.55"><Lines P={P} land={land} t={t} /></g>
            {zones.map(({ z, ...b }) => {
              const ink = z.score === null ? t.ink : divergingFill(z.score, t).ink, x = b.x + b.w / 2, y = b.y + b.h / 2, tall = land && b.w < 130;
              const word = z.score === null ? "Not enough minutes" : zoneWord(z.score);
              const text = <><T x={x} y={y - 10} anchor="middle" size={15} weight={700} fill={ink}>{fitText(z.label, (tall ? b.h : b.w) - 12, 15, 700)}</T><T x={x} y={y + 10} anchor="middle" size={13} weight={500} fill={ink}>{word}</T></>;
              return <g key={z.key} transform={tall ? `rotate(-90 ${x} ${y})` : undefined}>{text}</g>;
            })}
          </>
        )}
      </Frame>
    );
  }

  const fmt = props.format ?? eurTick, most = land ? 3 : PH < 440 ? 1 : 2, tiny = !land && PH < 360, slots = new Map<string, PitchPlayer[]>();
  for (const p of props.players) {
    const s = SLOT_ALIAS[p.slot] ?? p.slot;
    if (PITCH_SLOTS[s]) slots.set(s, [...(slots.get(s) ?? []), p]);
  }
  const lost = props.players.filter((p) => !PITCH_SLOTS[SLOT_ALIAS[p.slot] ?? p.slot]);
  const maxPill = land ? w / 6 - 10 : w / 3 - 8, marks: Mark[] = [], pills: { x: number; y: number; w: number; text: string; more: boolean }[] = [], heads: { x: number; y: number; s: string }[] = [];
  for (const [s, ps] of slots) {
    ps.sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
    const at = PITCH_SLOTS[s], [px, py] = P(at.along, at.across), shown = ps.slice(0, tiny ? 1 : ps.length === most + 1 ? most + 1 : most), rest = ps.slice(shown.length), n = shown.length + (rest.length && !tiny ? 1 : 0);
    const y0 = Math.min(Math.max(py - (n * 23) / 2 + 7, 18), 1 + h - n * 23 - 4);
    const tail = tiny && rest.length ? ` +${rest.length}` : "", texts = [...shown.map((p) => fitText(surname(p.name), maxPill - 16 - (tail ? 20 : 0), 12, 600) + tail), ...(rest.length && !tiny ? [`+${rest.length} more`] : [])];
    const pw = Math.max(...texts.map((x) => textWidth(x, 12, 600))) + 18, x = Math.min(Math.max(px - pw / 2, ox + 4), ox + w - pw - 4);
    heads.push({ x: x + pw / 2, y: y0 - 8, s: at.short });
    texts.forEach((text, i) => {
      const p = shown[i];
      pills.push({ x, y: y0 + i * 23, w: pw, text, more: !p });
      marks.push({ x, y: y0 + i * 23, w: pw, h: 20, pick: p?.name, tip: p ? { title: p.name, note: p.sub ?? p.slot, lines: [{ label: "", value: p.value === null ? "No price" : fmt(p.value) }] }
        : { title: `${at.short}, ${rest.length} more`, lines: rest.map((q) => ({ label: q.name, value: q.value === null ? "–" : fmt(q.value) })) } });
    });
  }
  if (tiny && c.fixed) return <PitchNames c={c} slots={slots} H={PH} />;
  return (
    <Frame c={c} H={PH + (lost.length ? 22 : 0)} marks={marks} onPick={props.onPick} label={`Squad by position: ${[...slots].map(([s, ps]) => `${s} ${ps.length}`).join(", ")}`}>
      {(on) => (
        <>
          {pitch}<Lines P={P} land={land} t={t} />
          {heads.map((d) => <T key={d.s} x={d.x} y={d.y} anchor="middle" size={11} weight={700} fill={t.ink2} halo={t.pitch}>{d.s}</T>)}
          {pills.map((p, i) => (
            <g key={i}><rect x={p.x} y={p.y} width={p.w} height="20" rx="10" fill={on === i ? t.under : p.more ? t.pitchLine : "#FFFFFF"} /><T x={p.x + p.w / 2} y={p.y + 10} anchor="middle" weight={600} fill={on === i ? "#FFFFFF" : p.more ? t.ink : DARK_TEXT}>{p.text}</T></g>
          ))}
          {lost.length > 0 && <T x={ox} y={PH + 12} fill={t.ink2}>{`Position not recorded: ${lost.map((p) => surname(p.name)).join(", ")}`}</T>}
        </>
      )}
    </Frame>
  );
}

const BANDS = [["Centre-Forward"], ["Left Winger", "Attacking Midfield", "Right Winger"], ["Central Midfield"], ["Defensive Midfield"], ["Left-Back", "Centre-Back", "Right-Back"], ["Goalkeeper"]];
/** The squad in a video, where a "+3" would hide who they are: every surname, wrapped under its position. */
function PitchNames({ c, slots, H }: { c: Chart; slots: Map<string, PitchPlayer[]>; H: number }) {
  const { W, theme: t } = c, side = W * 0.28, pad = 5;
  const bands = BANDS.map((b) => b.filter((s) => slots.has(s))).filter((b) => b.length).map((b) => b.map((s) => {
    const wing = /^(Left|Right)/.test(s), w = (b.some((x) => /^(Left|Right)/.test(x)) ? (wing ? side : W - 2 * side) : W) - 14, lines: string[] = [];
    for (const p of slots.get(s)!) { const l = lines[lines.length - 1], n = surname(p.name); if (l !== undefined && textWidth(`${l}, ${n}`, 12, 600) <= w) lines[lines.length - 1] = `${l}, ${n}`; else lines.push(n); }
    return { s, x: s.startsWith("Left") ? side / 2 : s.startsWith("Right") ? W - side / 2 : W / 2, w, lines };
  }));
  const need = bands.map((b) => 16 + 15 * Math.max(...b.map((x) => x.lines.length))), gap = (H - 2 * pad - need.reduce((a, b) => a + b, 0)) / bands.length;
  let y = pad;
  return (
    <Frame c={c} H={H} label={`Squad by position: ${[...slots].map(([s, ps]) => `${s} ${ps.map((p) => p.name).join(", ")}`).join("; ")}`}>
      {() => (
        <>
          <rect x={1} y={1} width={W - 2} height={H - 2} rx="3" fill={t.pitch} />
          <Lines P={(along, across) => [1 + (across / 68) * (W - 2), 1 + (1 - along / 105) * (H - 2)]} land={false} t={t} />
          {bands.map((b, i) => {
            const top = y + Math.max(0, gap) / 2;
            y += need[i] + gap;
            return b.map((x) => (
              <g key={x.s}>
                <T x={x.x} y={top + 7} anchor="middle" weight={700} fill={t.series[0]} halo={t.pitch}>{PITCH_SLOTS[x.s].short}</T>
                {x.lines.map((l, k) => <T key={l} x={x.x} y={top + 22 + k * 15} anchor="middle" size={12} weight={600} fill={t.ink} halo={t.pitch}>{fitText(l, x.w + 8, 12, 600)}</T>)}
              </g>
            ));
          })}
        </>
      )}
    </Frame>
  );
}
