import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { loadAccount } from "../lib/account";
import { GAMES, type GameKey } from "../lib/nav";
import type { useDaily } from "../lib/useDaily";
import PageHeader from "./PageHeader";
import PlayerBar from "./PlayerBar";
import { ErrorBox, Skeleton } from "./Status";

type Daily = ReturnType<typeof useDaily<object, never>>;
/** The top of every daily game: title, which puzzle, points, and anything that stands in the way of playing. */
export function GameHead({ game, d, how, tone, children }: { game: GameKey; d: Pick<Daily, "g" | "title" | "stale" | "refresh" | "load" | "puzzle">; /** The rules in a sentence or two. */ how: string; tone: "blue" | "orange" | "pitch" | "night"; children?: ReactNode }) {
  return (
    <>
      <PageHeader title={GAMES[game].name} eyebrow={d.title || "Daily game"} tone={tone} finding={how} motif={game === "sheet" ? "goal" : game === "four" ? "box" : "swap"}
                  actions={<div className="curl-run">{children}<div><b>{d.g.points.toLocaleString("en-GB")}</b><span>points</span></div></div>} />
      <PlayerBar g={d.g} game={game} />
      {d.stale && <div className="notice good" role="status">A new day, a new puzzle. <button type="button" className="link-btn" onClick={d.refresh}>Play today's</button></div>}
      {!d.puzzle && (d.load.error ? /No puzzle/.test(d.load.error) ? <div className="notice">There's no such puzzle. <Link to={GAMES[game].to}>Play today's</Link></div> : <ErrorBox error={d.load.error} retry={d.load.retry} />
        : <Skeleton shape="chart" height={360} what="Loading the puzzle" />)}
    </>
  );
}

/** Copies the result, or opens the phone's share sheet. */
export function ShareResult({ text }: { text: string }) {
  const [copied, setCopied] = useState("");
  const send = async () => {
    if (matchMedia("(pointer: coarse)").matches && navigator.share) { try { await navigator.share({ text }); return; } catch (e) { if ((e as Error).name === "AbortError") return; } }
    try { await navigator.clipboard.writeText(text); setCopied("yes"); } catch { setCopied("no"); }
  };
  return (
    <>
      <button type="button" className="btn orange" onClick={send}>{copied === "yes" ? "Copied" : "Share your result"}</button>
      <span role="status" className={copied === "no" ? "" : "sr-only"}>{copied === "yes" ? "Your result is copied, without any answers." : copied === "no" ? <>Copy this: <textarea readOnly rows={3} value={text} aria-label="Your result" onFocus={(e) => e.target.select()} /></> : ""}</span>
    </>
  );
}

/** What to do after a game, on the page itself. */
export function AfterGame({ head, points, text, other, more, moreLabel = "Play an earlier one", children }: { head: string; points: number; text: string; other: GameKey | null; more: (() => void) | null; moreLabel?: string; children?: ReactNode }) {
  return (
    <section className="card night game-after">
      <h2>{head}</h2>
      <p>{points} points. {other ? "Your next game is ready." : "That's all of today's games. New ones come at midnight."}</p>
      <div className="curl-acts">
        <ShareResult text={text} />
        {other && <Link className="btn light" to={GAMES[other].to}>Next game: {GAMES[other].name}</Link>}
        {more && <button type="button" className="btn light" onClick={more}>{moreLabel}</button>}
        {children}
        <Link className="btn light" to="/play#leaderboard">{loadAccount() ? "World leaderboard" : "See where you'd rank in the world"}</Link>
      </div>
    </section>
  );
}
