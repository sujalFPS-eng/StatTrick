import { useCallback, useContext, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { url, useApi } from "../lib/api";
import { eur } from "../lib/format";
import { PAIRS, points, right, shareText, type DeckCard, type DuelGame, type DuelPuzzle, type Pair, type Side } from "../lib/games";
import { ADDRESS, GAMES } from "../lib/nav";
import { useDaily } from "../lib/useDaily";
import { DuelCards } from "../components/charts";
import { AfterGame, GameHead } from "../components/GameParts";
import GoalDialog from "../components/GoalDialog";
import PageHeader from "../components/PageHeader";
import { ErrorBox, Skeleton } from "../components/Status";
import { ShareContext, type ShareSpec } from "../components/share/types";

const born = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
/** The number behind the question, as a fan would say it. */
export const valueText = (kind: Pair["kind"], v: number | string) => (kind === "value" ? eur(v) : kind === "age" ? `Born ${born(String(v))}` : kind === "height" ? `${v} cm` : kind === "caps" ? `${v} games` : `${v} goals`);

export default function HigherLower() {
  const [sp] = useSearchParams();
  return sp.get("mode") === "endless" ? <Endless /> : <Ten />;
}

/** Today's ten pairs, the same for everyone. */
function Ten() {
  const d = useDaily<DuelPuzzle, DuelGame>("duel", { picks: [] }), { puzzle } = d, picks = d.open.picks;
  // the pair just answered stays on screen until Next
  const [shown, setShown] = useState<number | null>(null), [cheer, setCheer] = useState(false), share = useContext(ShareContext), next = useRef<HTMLButtonElement>(null), [, setSp] = useSearchParams();
  useEffect(() => { setShown(null); setCheer(false); }, [d.date]);
  const marks = puzzle ? picks.map((p, i) => (p === right(puzzle.pairs[i]) ? "g" : "x")).join("") : "", at = shown ?? picks.length, over = picks.length === PAIRS, pair = puzzle?.pairs[at];
  const pick = (side: "a" | "b") => {
    if (!puzzle || shown !== null || over) return;
    const now = [...picks, side], m = now.map((p, i) => (p === right(puzzle.pairs[i]) ? "g" : "x")).join("");
    setShown(picks.length); d.save({ picks: now }, now.length === PAIRS ? m : null);
    requestAnimationFrame(() => next.current?.focus({ preventScroll: true }));
  };
  const go = () => { setShown(null); if (over) setCheer(true); };
  const won = marks.split("g").length - 1, pts = points("duel", marks), endless = () => setSp({ mode: "endless" });
  return (
    <>
      <GameHead game="duel" d={d} tone="blue" how="Ten pairs of players. Tap the one you think is right. 10 points each." />
      {puzzle && (
        <>
          <ol className="duel-steps" aria-label="Your answers">{puzzle.pairs.map((_, i) => <li key={i} className={marks[i] ? `is-${marks[i]}` : i === at ? "is-now" : ""}><span aria-hidden="true">{marks[i] === "g" ? "✓" : marks[i] === "x" ? "✖" : i + 1}</span><span className="sr-only">{marks[i] === "g" ? "right" : marks[i] === "x" ? "wrong" : i === at ? "now" : "to come"}</span></li>)}</ol>
          {pair && !(over && shown === null) && (
            <section className="duel" aria-label={`Pair ${at + 1} of ${PAIRS}`}>
              <h2>{pair.question}</h2>
              <Two pair={pair} picked={shown === null ? null : picks[at]} onPick={pick} />
              <div className="duel-next" role="status">{shown !== null && <><b>{marks[at] === "g" ? "Right! +10" : "Not this time."}</b><button type="button" ref={next} className="btn orange" onClick={go}>{over ? "See your score" : "Next pair"}</button></>}</div>
            </section>
          )}
          {over && shown === null && (
            <>
              <AfterGame head={`${won} of ${PAIRS} right`} points={pts} text={shareText(GAMES.duel.name, "duel", puzzle.number, marks, d.address)} other={d.other} more={endless} moreLabel="Keep going, no limit">
                {d.more && <button type="button" className="btn light" onClick={d.more}>Play an earlier one</button>}
              </AfterGame>
              <section className="card"><h2>The ten pairs</h2>
                <ol className="duel-list">{puzzle.pairs.map((p, i) => (
                  <li key={i}><span className={`curl-chip ${marks[i] === "g" ? "yes" : "no"}`}>{marks[i] === "g" ? "✓ Right" : "✖ Wrong"}</span>
                    <div><small>{p.question}</small>{(["a", "b"] as const).map((s) => <span key={s} className={right(p) === s ? "win" : ""}>{p[s].name} <b>{valueText(p.kind, p[s].value)}</b></span>)}</div>
                    {share && <button type="button" className="btn-sm" onClick={() => share(clip(p))}>Make a video</button>}</li>))}</ol>
              </section>
            </>
          )}
          {cheer && <GoalDialog won={won >= 5} title={won === PAIRS ? "A perfect ten!" : `${won} of ${PAIRS} right`} points={pts} sum={d.g.points} other={d.other} more={{ label: "Keep going, no limit", go: endless }}
                                onLogin={d.g.askLogin && (() => { setCheer(false); d.g.askLogin?.(); })} onClose={() => setCheer(false)}>{won === PAIRS ? "Nobody can beat that." : won >= 7 ? "You know your football." : "There's a new ten tomorrow."}</GoalDialog>}
        </>
      )}
    </>
  );
}

/** One more pair after every right answer, on market price. Ends at the first mistake. For fun: no points. */
function Endless() {
  const deck = useApi<DeckCard[]>(url("/game/daily/deck")), d = useDaily<DuelPuzzle, DuelGame>("duel", { picks: [] }), { best } = d.g.plays;
  const [pair, setPair] = useState<Pair | null>(null), [picked, setPicked] = useState<"a" | "b" | null>(null), [run, setRun] = useState(0), used = useRef(new Set<number>()), next = useRef<HTMLButtonElement>(null), [, setSp] = useSearchParams();
  const deal = useCallback((stay: Side | null, n: number) => {
    const all = deck.data ?? [];
    if (!stay) used.current = new Set();
    // closer in price the longer you last, never closer than 15%
    const far = Math.max(1.5, 5 - n * 0.35), free = () => all.filter((c) => !used.current.has(c[0]) && c[4] > 0), any = <T,>(l: T[]) => l[Math.floor(Math.random() * l.length)];
    if (free().length < 30) used.current = new Set(stay ? [stay.id] : []);
    const side = (c: DeckCard): Side => ({ id: c[0], name: c[1], club: c[2], shirt: c[3], legend: false, value: c[4] }), a = stay ?? side(any(free().slice(0, 150)));
    used.current.add(a.id);
    const v = Number(a.value), gap = (c: DeckCard) => Math.max(c[4], v) / Math.min(c[4], v), fair = free().filter((c) => gap(c) >= 1.15), b = side(any(fair.filter((c) => gap(c) <= far).length ? fair.filter((c) => gap(c) <= far) : fair));
    used.current.add(b.id);
    setPair({ kind: "value", question: "Who is worth more right now?", a, b }); setPicked(null);
  }, [deck.data]);
  useEffect(() => { if (deck.data?.length) deal(null, 0); }, [deck.data, deal]);
  const ok = pair && picked ? picked === right(pair) : null;
  const pick = (s: "a" | "b") => {
    if (!pair || picked) return;
    setPicked(s);
    if (s === right(pair)) { const n = run + 1; setRun(n); if (n > best) d.g.keepPlays((p) => ({ ...p, best: Math.max(p.best, n) })); }
    requestAnimationFrame(() => next.current?.focus({ preventScroll: true }));
  };
  return (
    <>
      <PageHeader title="Higher or Lower" eyebrow="No limit" tone="blue" motif="swap" finding="Keep going until you're wrong. This one is for your record, not for points."
                  actions={<div className="curl-run"><div><b>{run}</b><span>in a row</span></div><div><b>{best}</b><span>your record</span></div></div>} />
      <div className="curl-who"><button type="button" className="link-btn" onClick={() => setSp({})}>← Today's ten pairs</button></div>
      {deck.error && <ErrorBox error={deck.error} retry={deck.retry} />}
      {!pair && !deck.error && <Skeleton shape="chart" height={320} what="Loading players" />}
      {pair && (
        <section className="duel" aria-label="Which player">
          <h2>{pair.question}</h2>
          <Two pair={pair} picked={picked} known={run > 0 && !picked ? "a" : null} onPick={pick} />
          <div className="duel-next" role="status">{picked && <><b>{ok ? `Right! ${run} in a row` : `Out! You got ${run}${run && run >= best ? ", your record" : ""}.`}</b>
            <button type="button" ref={next} className="btn orange" onClick={() => { if (ok) deal(pair.b, run); else { setRun(0); deal(null, 0); } }}>{ok ? "Next player" : "Try again"}</button></>}</div>
        </section>
      )}
    </>
  );
}

export function Two({ pair, picked, held = null, known = null, onPick }: { pair: Pair; picked: "a" | "b" | "none" | null; /** Picked, with the answer still to come. */ held?: "a" | "b" | null; /** Already shown before the pick. */ known?: "a" | "b" | null; onPick: (s: "a" | "b") => void }) {
  const win = right(pair);
  return (
    <div className="duel-two">
      {(["a", "b"] as const).map((s) => {
        const p = pair[s], show = picked !== null || known === s;
        return (
          <button key={`${p.id}-${pair.kind}`} type="button" className={`duel-card ${s}${picked ? (win === s ? " win" : " lose") : held ? (held === s ? " held" : " lose") : ""}`} disabled={picked !== null || held !== null} onClick={() => onPick(s)}>
            <span className="duel-shirt" aria-hidden="true"><svg viewBox="0 0 100 92"><path d="M32 4 6 18l10 24 10-5v51h48V37l10 5 10-24L68 4c-3 9-33 9-36 0Z" /></svg>{p.shirt ?? (p.legend ? "★" : "")}</span>
            <strong>{p.name}</strong>
            <span className="duel-club">{p.legend ? "Legend" : p.club}</span>
            <span className="duel-value">{show ? valueText(pair.kind, p.value) : "?"}</span>
            {held === s && <span className="duel-mark">Your pick</span>}
            {picked && <span className="duel-mark">{win === s ? "✓ This one" : picked === s ? "✖ Your pick" : ""}</span>}
          </button>
        );
      })}
    </div>
  );
}

/** The question for five seconds, then the answer. */
function clip(p: Pair): ShareSpec {
  const side = (s: "a" | "b") => ({ name: p[s].name, note: p[s].legend ? "Legend" : p[s].club ?? "", value: valueText(p.kind, p[s].value), win: right(p) === s });
  return { hook: p.question, source: p.kind === "value" ? "Market value: FotMob and Transfermarkt estimates, averaged" : p.kind === "goals" ? "Understat" : "Transfermarkt, Wikidata", path: GAMES.duel.to, endLine: `Play Higher or Lower: ${ADDRESS}`, fileName: `higher-or-lower-${p.kind}`,
    render: (r) => <DuelCards a={side("a")} b={side("b")} {...r} /> };
}
