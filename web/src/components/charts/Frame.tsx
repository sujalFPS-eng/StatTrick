import { useEffect, useRef, useState, type ReactNode } from "react";
import { FONT, type Chart } from "./shared";
import { clamp, textWidth } from "./geometry";
import Tooltip, { type Tip } from "./Tooltip";

/** Something with a tooltip: a point (w and h left out) or a box. `pick` is what a click or Enter opens. */
export interface Mark { x: number; y: number; w?: number; h?: number; tip: Tip; pick?: string }

interface Props {
  c: Chart; H: number; label: string; marks?: Mark[];
  /** "near": closest mark within 24px. "x": closest by x, for lines with a crosshair. */
  snap?: "near" | "x";
  onPick?: (id: string) => void;
  children: (active: number | null) => ReactNode;
}

/** The SVG, its tooltip, and mouse, touch and keyboard: one tab stop, arrows move between marks, Enter opens, Esc closes. */
export default function Frame({ c, H, label, marks = [], snap = "near", onPick, children }: Props) {
  const [on, setOn] = useState<number | null>(null);
  const touch = useRef<{ is: boolean; was: number | null }>({ is: false, was: null });
  const live = !c.fixed && marks.length > 0;
  const active = live && on !== null && on < marks.length ? on : null;

  useEffect(() => {                               // tap anywhere else to close
    if (active === null) return;
    const close = (e: PointerEvent) => { if (!c.ref.current?.contains(e.target as Node)) setOn(null); };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [active, c.ref]);

  const find = (e: { clientX: number; clientY: number; currentTarget: Element }): number | null => {
    const r = e.currentTarget.getBoundingClientRect(), px = (e.clientX - r.left) / c.scale, py = (e.clientY - r.top) / c.scale;
    let best: number | null = null, bd = snap === "x" ? Infinity : 24;
    marks.forEach((m, i) => {
      const dx = px - clamp(px, m.x, m.x + (m.w ?? 0)), dy = py - clamp(py, m.y, m.y + (m.h ?? 0));
      const d = snap === "x" ? Math.abs(dx) : Math.hypot(dx, dy);
      if (d < bd) { bd = d; best = i; }
    });
    return best;
  };
  const m = active === null ? null : marks[active];
  const text = (t: Tip) => [t.title, ...(t.lines ?? []).map((l) => `${l.label} ${l.value}`), t.note].filter(Boolean).join(", ");

  return (
    <div ref={c.ref} className="chart-box" style={c.fixed ? { width: c.W * c.scale } : undefined}>
      <svg width={c.W * c.scale} height={H * c.scale} viewBox={`0 0 ${c.W} ${H}`} xmlns="http://www.w3.org/2000/svg" fontFamily={FONT}
           role={live ? "group" : "img"} aria-label={label} tabIndex={live ? 0 : undefined} style={{ display: "block", cursor: onPick && m?.pick ? "pointer" : undefined }}
           {...(live && {
             onPointerDown: (e) => { touch.current = { is: e.pointerType !== "mouse", was: active }; },
             onPointerMove: (e) => { if (e.pointerType === "mouse") setOn(find(e)); },
             onPointerLeave: (e) => { if (e.pointerType === "mouse") setOn(null); },
             onClick: (e) => {
               const i = find(e);
               setOn(i);                                                     // a first tap only shows the tooltip
               if (i !== null && marks[i].pick && (!touch.current.is || touch.current.was === i)) onPick?.(marks[i].pick);
             },
             onFocus: (e) => { if (e.currentTarget.matches(":focus-visible")) setOn((v) => v ?? 0); },
             onBlur: () => setOn(null),
             onKeyDown: (e) => {
               const n = marks.length, at = active ?? -1;
               const to = { ArrowRight: at + 1, ArrowDown: at + 1, ArrowLeft: at - 1, ArrowUp: at - 1, Home: 0, End: n - 1 }[e.key];
               if (to !== undefined) { e.preventDefault(); setOn(clamp(to, 0, n - 1)); }
               else if (e.key === "Escape") setOn(null);
               else if (e.key === "Enter" && m?.pick) onPick?.(m.pick);
             },
           } satisfies React.SVGProps<SVGSVGElement>)}>
        {children(active)}
      </svg>
      {m && <Tooltip tip={m.tip} x={(m.x + (m.w ?? 0) / 2) * c.scale} y={m.y * c.scale} below={(m.h ?? 0) * c.scale} />}
      {live && <div className="sr-only" aria-live="polite">{m ? text(m.tip) : ""}</div>}
    </div>
  );
}

interface TProps {
  x: number; y: number; children: ReactNode; size?: number; weight?: number; anchor?: "start" | "middle" | "end"; fill?: string;
  /** Outline in the surface colour, for text over marks. */
  halo?: string;
  /** Opacity; pass c.reveal for numbers. */
  o?: number;
}
/** Text centred on y (dy, not dominant-baseline: that one is lost in some SVG-to-image paths). */
export function T({ x, y, children, size = 12, weight = 400, anchor = "start", fill, halo, o = 1 }: TProps) {
  return <text x={x} y={y} dy=".35em" fontSize={size} fontWeight={weight} textAnchor={anchor} fill={fill} opacity={o < 1 ? o : undefined}
               {...(halo && { stroke: halo, strokeWidth: 4, strokeLinejoin: "round" as const, paintOrder: "stroke" })}>{children}</text>;
}

export interface LegendItem { label: string; color: string; shape?: "square" | "dot" | "ring" | "dash" | "bar" }
/** Legend drawn inside the SVG, so an exported chart keeps it. Returns its height and the drawing. */
export function legend(items: LegendItem[], W: number, ink: string, y0 = 0): { h: number; node: ReactNode } {
  if (!items.length) return { h: 0, node: null };
  let x = 0, row = 0;
  const at = items.map((it) => {
    const w = 18 + textWidth(it.label, 12, 500);
    if (x > 0 && x + w > W) { x = 0; row++; }
    const p = { x, y: y0 + 9 + row * 20 };
    x += w + 18;
    return p;
  });
  return { h: (row + 1) * 20 + 8, node: (
    <g>{items.map((it, i) => {
      const { x: lx, y } = at[i];
      return (
        <g key={it.label}>
          {it.shape === "dash" ? <line x1={lx} x2={lx + 13} y1={y} y2={y} stroke={it.color} strokeWidth="1.5" strokeDasharray="4 3" />
            : it.shape === "ring" ? <circle cx={lx + 6} cy={y} r="4.5" fill="none" stroke={it.color} strokeWidth="2" />
            : it.shape === "dot" ? <circle cx={lx + 6} cy={y} r="5" fill={it.color} />
            : it.shape === "bar" ? <rect x={lx} y={y - 4} width="13" height="8" rx="4" fill={it.color} />
            : <rect x={lx + 1} y={y - 5} width="10" height="10" rx="3" fill={it.color} />}
          <T x={lx + 18} y={y} weight={500} fill={ink}>{it.label}</T>
        </g>
      );
    })}</g>
  ) };
}

/** A message where a chart can't be drawn. */
export const NoChart = ({ children }: { children: ReactNode }) => <p className="muted small">{children}</p>;
