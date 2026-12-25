import { useEffect, useRef, useState } from "react";
import { url, useApi } from "../lib/api";
import { call } from "../lib/account";
import type { Candidate } from "../lib/curler";
import { points, shareText, SQUARES, type Check, type SheetGame, type SheetPuzzle, type Topic } from "../lib/games";
import { GAMES } from "../lib/nav";
import { useDaily } from "../lib/useDaily";
import { AfterGame, GameHead } from "../components/GameParts";
import GoalDialog from "../components/GoalDialog";
import GuessBox from "../components/GuessBox";

const BLANK: SheetGame = { squares: Array(SQUARES).fill(null), used: 0, done: false, wrong: [] };
export const short = (t: Topic) => (t.kind === "club" ? String(t.value) : t.label);
export const last = (n: string) => n.split(" ").slice(-1)[0];

/** Nine squares, nine guesses. A player has to fit the row and the column. */
export default function CleanSheet() {
  const d = useDaily<SheetPuzzle, SheetGame>("sheet", BLANK), { puzzle, open } = d, players = useApi<Candidate[]>(url("/game/players"));
  const [at, setAt] = useState(0), [busy, setBusy] = useState(false), [say, setSay] = useState<{ bad: boolean; text: string } | null>(null), [cheer, setCheer] = useState(false), lock = useRef(false), bar = useRef<HTMLDivElement>(null);
  const answers = useApi<{ count: number; names: string[] }[]>(open.done ? url("/game/daily/sheet/solutions", { date: d.date }) : null);
  useEffect(() => { setAt(Math.max(0, open.squares.findIndex((s) => !s))); setSay(null); setCheer(false); }, [d.date]);      // eslint-disable-line react-hooks/exhaustive-deps
  const marks = open.squares.map((s) => (s ? "g" : "x")).join(""), filled = open.squares.filter(Boolean).length, pts = points("sheet", marks), left = SQUARES - open.used;
  const end = (g: SheetGame) => { const m = g.squares.map((s) => (s ? "g" : "x")).join(""); d.save({ ...g, done: true }, m); window.setTimeout(() => setCheer(true), 600); };
  const guess = async (id: number) => {
    if (lock.current || !puzzle || open.done || open.squares[at]) return;
    lock.current = true; setBusy(true); setSay(null);
    try {
      const r = await call<Check>(`/game/daily/sheet/check?date=${d.date}&square=${at}&guess=${id}`);
      if (r.ok === null) { setSay({ bad: false, text: `We don't know enough about ${r.name} to say, so this guess is free. Try someone else.` }); return; }
      const next: SheetGame = { ...open, used: open.used + 1, squares: r.ok ? open.squares.map((s, i) => (i === at ? [r.id, r.name] : s)) : open.squares, wrong: r.ok ? open.wrong : [...open.wrong, r] };
      setSay(r.ok ? { bad: false, text: `Yes, ${r.name} fits.` } : { bad: true, text: `${r.name} doesn't fit "${r.misses[0]}". ${r.misses.some((m) => m.startsWith("From")) || !r.clubs.length ? `Country: ${r.country}.` : `Clubs we have: ${r.clubs.join(", ")}.`}` });
      if (next.used >= SQUARES) end(next); else { d.save(next, null); if (r.ok) setAt(next.squares.findIndex((s) => !s)); }
    } catch { setSay({ bad: true, text: "We can't reach the game. No guess was used. Try again in a few seconds." }); }
    // the answer makes the box taller: keep all of it on screen
    finally { lock.current = false; setBusy(false); requestAnimationFrame(() => bar.current?.scrollIntoView({ block: "nearest" })); }
  };
  const row = puzzle?.rows[Math.floor(at / 3)], col = puzzle?.cols[at % 3];
  return (
    <>
      <GameHead game="sheet" d={d} tone="pitch" how="Fill the nine squares. Each player has to fit the row and the column. Nine guesses, and nobody plays twice.">
        {puzzle && !open.done && <div><b>{left}</b><span>{left === 1 ? "guess left" : "guesses left"}</span></div>}
      </GameHead>
      {puzzle && (
        <div className="sheet-wrap">
          <div className="sheet" role="grid" aria-label="The grid">
            <div role="row"><span role="gridcell" />{puzzle.cols.map((c) => <div key={c.label} role="columnheader" className="sheet-head">{short(c)}</div>)}</div>
            {puzzle.rows.map((r, y) => (
              <div role="row" key={r.label}>
                <div role="rowheader" className="sheet-head">{short(r)}</div>
                {puzzle.cols.map((c, x) => {
                  const i = y * 3 + x, s = open.squares[i], a = answers.data?.[i];
                  return (
                    <div role="gridcell" key={c.label}>
                      <button type="button" className={`sheet-sq${s ? " full" : ""}${!open.done && i === at ? " on" : ""}`} disabled={!!s || open.done} aria-pressed={!open.done && i === at} aria-label={`${r.label}, ${c.label}: ${s ? s[1] : "empty"}`} onClick={() => { setAt(i); setSay(null); }}>
                        {s ? <strong>{last(s[1])}</strong> : open.done && a ? <span className="could">{a.names.slice(0, 2).map(last).join(", ")}</span> : <span aria-hidden="true">+</span>}
                        {open.done && a && <small>{a.count} fit</small>}
                      </button>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
          {!open.done && row && col && (
            <div className="curl-bar sheet-bar" ref={bar}>
              <div className="sheet-ask"><b>{row.label}</b> and <b>{col.label.charAt(0).toLowerCase() + col.label.slice(1)}</b></div>
              {say && <div className={`notice${say.bad ? "" : " good"}`} role="status">{say.text}</div>}
              {players.error && <div className="notice" role="alert">The player list didn't load. <button type="button" className="link-btn" onClick={players.retry}>Try again</button></div>}
              <GuessBox list={players.data ?? []} busy={busy} tried={[...open.squares.flatMap((s) => (s ? [s[0]] : [])), ...open.wrong.filter((w) => w.misses.some((m) => m === row.label || m === col.label)).map((w) => w.id)]} onGuess={guess} hint="Who fits?" act="Place" label={`A player for: ${row.label}, ${col.label}`} />
            </div>
          )}
        </div>
      )}
      {puzzle && !open.done && <button type="button" className="link-btn sheet-end" onClick={() => end(open)}>Finish now and see the answers</button>}
      {puzzle && open.done && <AfterGame head={filled === SQUARES ? "A clean sheet: nine out of nine" : `${filled} of 9 squares filled`} points={pts} text={shareText(GAMES.sheet.name, "sheet", puzzle.number, marks, d.address)} other={d.other} more={d.more} />}
      {puzzle && open.done && <p className="muted small sheet-note">Legends' careers come from Wikidata. Clubs count for any senior spell we know of. Short loans can be missing. World Cup and Champions League winners count if they were in the squad.</p>}
      {puzzle && cheer && open.done && <GoalDialog won={filled >= 5} title={filled === SQUARES ? "A clean sheet!" : `${filled} of 9 filled`} points={pts} sum={d.g.points} other={d.other} more={d.more && { label: "Play an earlier one", go: () => { setCheer(false); d.more?.(); } }}
                                       onLogin={d.g.askLogin && (() => { setCheer(false); d.g.askLogin?.(); })} onClose={() => setCheer(false)}>{filled === SQUARES ? "Nine squares, nine players." : "The grid now shows who else would fit."}</GoalDialog>}
    </>
  );
}
