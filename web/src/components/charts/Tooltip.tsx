import { useLayoutEffect, useRef, useState } from "react";

export interface Tip { title: string; lines?: { label: string; value: string; color?: string }[]; note?: string }

/** One tooltip for every chart. x, y: the mark's top centre in px inside the (position: relative) chart box. */
export default function Tooltip({ tip, x, y, below = 0 }: { tip: Tip; x: number; y: number; below?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<{ left: number; top: number } | null>(null);
  useLayoutEffect(() => {
    const el = ref.current, box = el?.parentElement?.getBoundingClientRect();
    if (!el || !box) return;
    const w = el.offsetWidth, h = el.offsetHeight, gap = 12;
    const room = document.documentElement.clientWidth;
    const left = Math.max(8 - box.left, Math.min(x - w / 2, room - 8 - w - box.left));
    setAt({ left, top: box.top + y - h - gap < 8 ? y + below + gap : y - h - gap });         // flip under the mark near the top edge
  }, [x, y, below, tip]);
  return (
    <div ref={ref} className="chart-tip" aria-hidden="true" style={at ?? { left: 0, top: 0, visibility: "hidden" }}>
      <strong>{tip.title}</strong>
      {tip.lines?.map((l) => (
        <div key={l.label}>{l.color && <span className="swatch" style={{ background: l.color }} />}<b>{l.value}</b> {l.label}</div>
      ))}
      {tip.note && <div className="tip-note">{tip.note}</div>}
    </div>
  );
}
