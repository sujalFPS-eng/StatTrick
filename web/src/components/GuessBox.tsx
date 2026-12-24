import { useId, useMemo, useRef, useState } from "react";
import { fold, search, type Candidate } from "../lib/curler";

interface Props { list: Candidate[]; busy: boolean; /** Ids already tried. */ tried: number[]; onGuess: (id: number) => void; /** What to type, and what the button says. */ hint?: string; act?: string; /** The question, for screen readers. */ label?: string }

/** Pick a name, then press Guess: a slip of the thumb never costs a turn. Searches in the browser, so it answers at once. */
export default function GuessBox({ list, busy, tried, onGuess, hint = "Who is it?", act = "Guess", label = "Your guess" }: Props) {
  const [q, setQ] = useState(""), [pick, setPick] = useState<Candidate | null>(null), [open, setOpen] = useState(false), [active, setActive] = useState(0), [say, setSay] = useState("");
  const id = useId(), input = useRef<HTMLInputElement>(null), keys = useMemo(() => list.map((c) => ` ${fold(c[1])}`), [list]);
  const hits = useMemo(() => (pick ? [] : search(list, keys, q)), [list, keys, q, pick]);
  const show = open && hits.length > 0, none = !pick && fold(q).length >= 3 && !hits.length && list.length > 0;
  const choose = (c: Candidate) => { setPick(c); setQ(c[1]); setOpen(false); setSay(""); input.current?.focus(); };
  const go = () => {
    if (!pick || busy) { if (!pick) { setSay(q ? "Pick a name from the list first." : "Type a player's name first."); input.current?.focus(); } return; }
    if (tried.includes(pick[0])) { setSay(`You've already tried ${pick[1]}. Pick someone else.`); return; }
    onGuess(pick[0]); setPick(null); setQ("");
  };
  return (
    <form className="guess-box" onSubmit={(e) => { e.preventDefault(); if (show && !pick) choose(hits[active]); else go(); }}>
      <div className="search">
        <label className="sr-only" htmlFor={`${id}-in`}>{label}</label>
        <input id={`${id}-in`} ref={input} role="combobox" aria-expanded={show} aria-controls={`${id}-list`} aria-activedescendant={show ? `${id}-${active}` : undefined} aria-autocomplete="list"
               autoComplete="off" autoCorrect="off" spellCheck={false} enterKeyHint="go" placeholder={list.length ? hint : "Loading players…"} value={q}
               onChange={(e) => { setQ(e.target.value); setPick(null); setActive(0); setOpen(true); setSay(""); }} onFocus={() => setOpen(true)} onBlur={() => window.setTimeout(() => setOpen(false), 150)}
               onKeyDown={(e) => {
                 if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setOpen(true); setActive((a) => (hits.length ? (a + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % hits.length : 0)); }
                 else if (e.key === "Escape") setOpen(false);
               }} />
        {show && (
          <ul id={`${id}-list`} role="listbox" aria-label="Players">
            {hits.map((c, i) => (
              <li key={c[0]} id={`${id}-${i}`} role="option" aria-selected={i === active} onMouseDown={(e) => { e.preventDefault(); choose(c); }}>
                <span>{c[1]}</span><small>{tried.includes(c[0]) ? "already tried" : [c[2], c[3]].filter(Boolean).join(" · ")}</small>
              </li>
            ))}
          </ul>
        )}
      </div>
      <button type="submit" className="btn orange" disabled={busy || !list.length}>{act}</button>
      <div role="status" className={say || none ? "guess-say" : "sr-only"}>{say || (none ? "No player by that name in the game. It has the top five leagues, this season and last, and about 650 legends." : "")}</div>
    </form>
  );
}
