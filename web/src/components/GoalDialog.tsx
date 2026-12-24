import { useEffect, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { GAMES, type GameKey } from "../lib/nav";

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const CONFETTI = Array.from({ length: 26 }, (_, i) => ({ left: `${(i * 37 + 6) % 100}%`, animationDelay: `${0.75 + (i % 7) * 0.06}s`, animationDuration: `${1.5 + (i % 5) * 0.22}s`, "--turn": `${(i % 2 ? 1 : -1) * (240 + (i % 4) * 90)}deg`, "--drift": `${((i * 29) % 80) - 40}px` }) as React.CSSProperties);

interface Props {
  won: boolean; title: string; points: number;
  /** All points, this game's included. */
  sum: number;
  /** The next of today's games; null when all are finished. */
  other: GameKey | null;
  /** More of this game. */
  more: { label: string; go: () => void } | null;
  /** For guests; null when logged in. */
  onLogin: (() => void) | null; onClose: () => void;
  /** Small print at the end. */
  note?: string;
  /** What happened, in a sentence. */
  children: ReactNode;
}
/** The end of a game: the shot, the points counting up, and a way to play on. */
export default function GoalDialog({ won, title, points, sum, other, more, onLogin, onClose, note, children }: Props) {
  const box = useRef<HTMLDialogElement>(null), [shown, setShown] = useState(won && !calm() ? 0 : points), go = useNavigate();
  useEffect(() => {
    const page = document.documentElement, was = page.style.overflow;
    box.current?.showModal();
    page.style.overflow = "hidden";
    return () => { page.style.overflow = was; };
  }, []);
  useEffect(() => {
    if (!won || calm()) { setShown(points); return; }
    let raf = 0;
    const t0 = performance.now() + 750;                                  // the ball reaches the net first
    const step = (now: number) => { const k = Math.min(1, Math.max(0, (now - t0) / 800)); setShown(Math.round(points * (1 - (1 - k) ** 3))); if (k < 1) raf = requestAnimationFrame(step); };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [won, points]);
  return (
    <dialog ref={box} className={`goal${won ? " won" : ""}`} aria-labelledby="goal-title" onCancel={(e) => { e.preventDefault(); onClose(); }} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="goal-pic" aria-hidden="true">
        <svg viewBox="0 0 400 190">
          <path className="grass" d="M0 160H400V190H0Z" />
          <g className="net"><path d="M95 40V160M130 40V160M165 40V160M200 40V160M235 40V160M270 40V160M305 40V160M60 64H340M60 88H340M60 112H340M60 136H340" /></g>
          <path className="posts" d="M60 160V40H340V160" />
          <g className="ball"><circle r="11" /><path d="M0-5L4.8-1.5 2.9 4H-2.9L-4.8-1.5Z" /></g>
        </svg>
        {won && CONFETTI.map((s, i) => <i key={i} className={`bit b${i % 4}`} style={s} />)}
      </div>
      <div className="goal-text">
        <h2 id="goal-title">{title}</h2>
        <p className="goal-pts"><b aria-hidden="true">{points ? `+${shown}` : "0"}</b><span aria-hidden="true">points</span><span className="sr-only">{points} points.</span></p>
        <p>{children} {sum > points ? `You have ${sum.toLocaleString("en-GB")} in total.` : ""}</p>
        <div className="goal-acts">
          {other && <button type="button" className="btn orange" onClick={() => go(GAMES[other].to)} autoFocus>Next game: {GAMES[other].name}</button>}
          {more && <button type="button" className={other ? "btn ghost" : "btn orange"} onClick={more.go} autoFocus={!other}>{more.label}</button>}
          <button type="button" className="btn ghost" onClick={onClose}>See my result</button>
        </div>
        {onLogin && <button type="button" className="link-btn" onClick={onLogin}>Save your points and play against friends</button>}
        {note && <p className="small muted">{note}</p>}
      </div>
    </dialog>
  );
}
