/* The four games as they are played in a 1v1: one round on screen, answers go to the server. */
import { useEffect, useRef, useState } from "react";
import { url, useApi } from "../../lib/api";
import type { Candidate, LineClue, MatesClue, PathClue } from "../../lib/curler";
import { MISTAKES, type Pair } from "../../lib/games";
import { PENALTY, type Move, type PairQuestion, type Round } from "../../lib/match";
import { Found, long } from "../../pages/BackFour";
import { short } from "../../pages/CleanSheet";
import { Career, ClueRow, GuessRow } from "../../pages/Curler";
import { Two } from "../../pages/HigherLower";
import GuessBox from "../GuessBox";

export interface BoardProps { round: Round; /** Seconds since this round appeared here. */ since: () => number; play: (guess: Move["g"] | "pass", square?: number) => Promise<void>; /** An answer is on its way. */ busy: boolean }

export function DuelBoard({ round, play }: BoardProps) {
  const [tapped, setTapped] = useState<"a" | "b" | null>(null), held = (round.mine?.moves[0]?.g as "a" | "b" | undefined) ?? tapped, q = round.question as PairQuestion;
  return (
    <section className="duel">
      <h2>{q.question}</h2>
      <Two pair={q as Pair} picked={null} held={held} onPick={(s) => { setTapped(s); play(s).catch(() => setTapped(null)); }} />
      <div className="duel-next" role="status">{held ? round.theirs && !round.theirs.done ? "Locked in. Waiting for the other answer." : "Locked in." : ""}</div>
    </section>
  );
}

/** Seconds left of the pause after a wrong guess. */
function usePause(round: Round, since: () => number): number {
  const wrong = [...(round.mine?.moves ?? [])].reverse().find((m) => m.ok === false), until = wrong ? wrong.t + PENALTY : 0, [left, set] = useState(0);
  useEffect(() => {
    const read = () => set(Math.max(0, Math.ceil(until - since())));
    read();
    if (!until) return;
    const id = setInterval(read, 100);
    return () => clearInterval(id);
  }, [until, since]);
  return left;
}
const Pause = ({ left }: { left: number }) => <div className="notice" role="status">Wrong. You can guess again in {left}.</div>;

export function CurlerBoard({ round, since, play, busy }: BoardProps) {
  const players = useApi<Candidate[]>(url("/game/players")), pause = usePause(round, since), clues = round.question.clues ?? [], line = clues[0] as LineClue, path = clues.find((c) => c.kind === "mates" || c.kind === "path") as PathClue | MatesClue | undefined;
  const moves = round.mine?.moves ?? [], done = !!round.mine?.done, got = moves.find((m) => m.ok);
  return (
    <>
      <div className="curl-bar">
        {done ? <div className="notice good" role="status">{got ? <>Yes, it's <b>{got.name}</b>! +{got.pts}</> : "You passed this one."} {round.theirs && !round.theirs.done && "Now see if your friend gets it."}</div> : (
          <>
            {pause > 0 && <Pause left={pause} />}
            {players.error && <div className="notice" role="alert">The player list didn't load. <button type="button" className="link-btn" onClick={players.retry}>Try again</button></div>}
            <div className="curl-row">
              <GuessBox list={players.data ?? []} busy={busy || pause > 0} tried={moves.map((m) => m.g as number)} onGuess={(id) => void play(id).catch(() => undefined)} />
              <button type="button" className="btn ghost" disabled={busy} onClick={() => void play("pass").catch(() => undefined)}>Pass</button>
            </div>
          </>
        )}
      </div>
      <div className="curl-grid">
        <section className="card curl-chart"><h2>Who is this?</h2><p className="muted small" style={{ margin: 0 }}>{line.spells ? "A legend. Each bar is a spell at a club, with league games and goals." : "The line is the player's market price through their career. The numbers below it are clubs."}</p>
          <Career name="Mystery player" line={line} clubs={path?.clubs} /></section>
        <section className="card curl-clues" aria-label="Clues"><h2>Clue {clues.length} of 6</h2>
          <ol aria-live="polite">{clues.map((c, i) => <ClueRow key={i} clue={c} at={i + 1} fresh={i > 0 && i === clues.length - 1} plain />).reverse()}</ol></section>
        {moves.some((m) => !m.ok) && <section className="card curl-guesses"><h2>Your guesses</h2>{moves.filter((m) => !m.ok).reverse().map((m) => <GuessRow key={m.g as number} g={{ id: m.g as number, name: m.name!, page: null, points: [], chips: m.chips! }} />)}</section>}
      </div>
    </>
  );
}

export function FourBoard({ round, play, busy }: BoardProps) {
  const players = round.question.players ?? [], names = new Map(players), moves = round.mine?.moves ?? [], last = moves[moves.length - 1];
  const [chosen, setChosen] = useState<number[]>([]), [order, setOrder] = useState<number[] | null>(null), [err, setErr] = useState("");
  const found = moves.filter((m) => m.ok), used = new Set(found.flatMap((m) => m.g as number[])), wrong = moves.filter((m) => m.ok === false).length, done = !!round.mine?.done;
  const left = (order ?? players.map((p) => p[0])).filter((i) => !used.has(i));
  const check = () => play(chosen).then(() => { setChosen((c) => (c === chosen ? [] : c)); setErr(""); }).catch((e) => setErr((e as Error).message));
  const say = err || (!last || chosen.length ? "" : last.ok ? `Yes: ${last.label}. +${last.pts}` : last.ok === null ? "True, these four share something. But at least one is needed in another group. No mistake counted." : last.close ? "So close: three of these belong together." : "These four don't belong together.");
  return (
    <section className="four" aria-label="The players">
      {found.map((m, i) => <Found key={m.label} g={{ label: m.label!, ids: m.g as number[] }} names={names} tone={i} note={`After ${Math.round(m.t)} seconds, +${m.pts}`} />)}
      {!done && <div className="four-grid" key={wrong} data-shake={wrong > 0 || undefined}>{left.map((i) => <button key={i} type="button" aria-pressed={chosen.includes(i)} className={`${chosen.includes(i) ? "on" : ""}${long(names.get(i)) ? " long" : ""}`} onClick={() => { setErr(""); setChosen((c) => (c.includes(i) ? c.filter((x) => x !== i) : c.length < 4 ? [...c, i] : c)); }}>{names.get(i)}</button>)}</div>}
      <div role="status" className="four-say">{done ? found.length === 4 ? "All four groups found!" : wrong === MISTAKES ? "Four mistakes: you're out." : "You're done." : say}</div>
      {!done && (
        <div className="four-bar">
          <div className="four-lives"><span aria-hidden="true">{Array.from({ length: MISTAKES }, (_, i) => <i key={i} className={i < MISTAKES - wrong ? "" : "gone"} />)}</span><span>{MISTAKES - wrong} {MISTAKES - wrong === 1 ? "mistake" : "mistakes"} left</span></div>
          <div className="four-acts">
            <button type="button" className="btn ghost" onClick={() => setOrder([...left].map((i) => [Math.random(), i]).sort((a, b) => a[0] - b[0]).map((x) => x[1]))}>Shuffle</button>
            <button type="button" className="btn ghost" disabled={!chosen.length} onClick={() => setChosen([])}>Clear</button>
            <button type="button" className="btn orange" disabled={chosen.length !== 4 || busy} onClick={check}>{chosen.length === 4 ? "Check" : `Pick ${4 - chosen.length} more`}</button>
          </div>
        </div>
      )}
      {!done && <Stop play={play} busy={busy} />}
    </section>
  );
}

/** Ends the round for this side. Asks twice: there's no way back. */
function Stop({ play, busy }: Pick<BoardProps, "play" | "busy">) {
  const [sure, setSure] = useState(false);
  return <div className="match-stop">{sure ? <>Stop here and keep your points? <button type="button" className="link-btn" disabled={busy} onClick={() => void play("pass").catch(() => undefined)}>Stop</button> <button type="button" className="link-btn" onClick={() => setSure(false)}>Play on</button></> : <button type="button" className="link-btn" onClick={() => setSure(true)}>I'm done</button>}</div>;
}

export function SheetBoard({ round, since, play, busy }: BoardProps) {
  const players = useApi<Candidate[]>(url("/game/players")), pause = usePause(round, since), { rows = [], cols = [] } = round.question, moves = round.mine?.moves ?? [], done = !!round.mine?.done, last = moves[moves.length - 1];
  const full = new Map(moves.filter((m) => m.ok).map((m) => [m.square!, m])), free = Array.from({ length: 9 }, (_, i) => i).filter((i) => !full.has(i)), [picked, setAt] = useState(0), [err, setErr] = useState(""), bar = useRef<HTMLDivElement>(null);
  const at = full.has(picked) ? free.find((i) => i > picked) ?? free[0] ?? 0 : picked, row = rows[Math.floor(at / 3)], col = cols[at % 3];
  const guess = (id: number) => play(id, at).then(() => setErr("")).catch((e) => setErr((e as Error).message)).finally(() => requestAnimationFrame(() => bar.current?.scrollIntoView({ block: "nearest" })));
  return (
    <div className="sheet-wrap">
      <div className="sheet" role="grid" aria-label="The grid">
        <div role="row"><span role="gridcell" />{cols.map((c) => <div key={c.label} role="columnheader" className="sheet-head">{short(c)}</div>)}</div>
        {rows.map((r, y) => (
          <div role="row" key={r.label}>
            <div role="rowheader" className="sheet-head">{short(r)}</div>
            {cols.map((c, x) => {
              const i = y * 3 + x, m = full.get(i);
              return <div role="gridcell" key={c.label}><button type="button" className={`sheet-sq${m ? " full" : ""}${!done && i === at ? " on" : ""}`} disabled={!!m || done} aria-pressed={!done && i === at} aria-label={`${r.label}, ${c.label}: ${m ? m.name : "empty"}`} onClick={() => { setAt(i); setErr(""); }}>
                {m ? <><strong>{m.name!.split(" ").slice(-1)[0]}</strong><small>+{m.pts}</small></> : <span aria-hidden="true">+</span>}</button></div>;
            })}
          </div>
        ))}
      </div>
      <div className="curl-bar sheet-bar" ref={bar}>
        {done || !row || !col ? <div className="notice good" role="status">{full.size === 9 ? "All nine filled!" : "You're done."}</div> : (
          <>
            <div className="sheet-ask"><b>{row.label}</b> and <b>{col.label.charAt(0).toLowerCase() + col.label.slice(1)}</b></div>
            {err ? <div className="notice" role="alert">{err}</div> : last?.ok === false && pause > 0 ? <div className="notice" role="status">{last.name} doesn't fit "{last.misses![0]}". You can guess again in {pause}.</div>
              : last?.ok === null ? <div className="notice good" role="status">We don't know enough about {last.name} to say, so this guess is free. Try someone else.</div> : last?.ok ? <div className="notice good" role="status">Yes, {last.name} fits. +{last.pts}</div> : null}
            {players.error && <div className="notice" role="alert">The player list didn't load. <button type="button" className="link-btn" onClick={players.retry}>Try again</button></div>}
            <GuessBox list={players.data ?? []} busy={busy || pause > 0} tried={moves.filter((m) => m.ok || m.square === at).map((m) => m.g as number)} onGuess={guess} hint="Who fits?" act="Place" label={`A player for: ${row.label}, ${col.label}`} />
            <Stop play={play} busy={busy} />
          </>
        )}
      </div>
    </div>
  );
}
