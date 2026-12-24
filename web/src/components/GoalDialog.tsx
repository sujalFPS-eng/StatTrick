import { useEffect, useRef, useState } from "react";
import { minute } from "../lib/curler";

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const CONFETTI = Array.from({ length: 26 }, (_, i) => ({ left: `${(i * 37 + 6) % 100}%`, animationDelay: `${0.75 + (i % 7) * 0.06}s`, animationDuration: `${1.5 + (i % 5) * 0.22}s`, "--turn": `${(i % 2 ? 1 : -1) * (240 + (i % 4) * 90)}deg`, "--drift": `${((i * 29) % 80) - 40}px` }) as React.CSSProperties);

interface Props {
  marks: string; name: string; daily: boolean; run: number;
  /** All points, this game's included. */
  sum: number; points: number;
  /** Opens another puzzle; null when none is left. */
  more: (() => void) | null;
  /** For guests; null when logged in. */
  onLogin: (() => void) | null; onClose: () => void;
}
/** The end of a game: the shot, the points counting up, and a way to play on. */
export default function GoalDialog({ marks, name, daily, run, sum, points, more, onLogin, onClose }: Props) {
  const won = marks.endsWith("g"), box = useRef<HTMLDialogElement>(null), [shown, setShown] = useState(won && !calm() ? 0 : points);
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
        <h2 id="goal-title">{won ? `Goal! It's ${name}` : `Full time. It was ${name}`}</h2>
        <p className="goal-pts"><b aria-hidden="true">{won ? `+${shown}` : "0"}</b><span aria-hidden="true">points</span><span className="sr-only">{points} points.</span></p>
        <p>{won ? `Found in the ${minute(marks.length)}th minute.` : daily ? "Your streak is safe: finishing the puzzle is enough." : "You'll get the next one."} {sum > points || !won ? `You have ${sum.toLocaleString("en-GB")} in total.` : ""}{daily && run > 1 ? ` ${run} days in a row.` : ""}</p>
        <div className="goal-acts">
          {more && <button type="button" className="btn orange" onClick={more} autoFocus>Play another player</button>}
          <button type="button" className="btn ghost" onClick={onClose}>See my result</button>
        </div>
        {onLogin && <button type="button" className="link-btn" onClick={onLogin}>Save your points and play against friends</button>}
        {more && daily && <p className="small muted">Extra players earn points too. Your next daily puzzle comes at midnight.</p>}
      </div>
    </dialog>
  );
}
