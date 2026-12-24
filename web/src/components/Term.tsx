import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { TERMS } from "../lib/glossary";

/** A word with its explanation one tap away, right where it is used. */
export default function Term({ k, children }: { k: string; children?: ReactNode }) {
  const [open, setOpen] = useState(false), [shift, setShift] = useState(0), box = useRef<HTMLSpanElement>(null), tip = useRef<HTMLSpanElement>(null), id = useId();
  useEffect(() => {
    if (!open) return;
    const r = tip.current?.getBoundingClientRect(), wide = document.documentElement.clientWidth;
    if (r) setShift(Math.min(0, wide - 12 - r.right) + Math.max(0, 12 - r.left));
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => { document.removeEventListener("pointerdown", away); setShift(0); };
  }, [open]);
  if (!TERMS[k]) return <>{children}</>;
  return (
    <span className="term" ref={box} onKeyDown={(e) => e.key === "Escape" && setOpen(false)} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
      <button type="button" aria-expanded={open} aria-describedby={open ? id : undefined} onClick={() => setOpen(!open)}>{children ?? TERMS[k][0]}</button>
      {open && <span className="term-tip" role="tooltip" id={id} ref={tip} style={{ transform: `translateX(${shift}px)` }}><b>{TERMS[k][0]}</b>{TERMS[k][1]}</span>}
    </span>
  );
}
