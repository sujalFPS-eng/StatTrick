import { useEffect, useId, useRef, useState } from "react";
import { getJson, url, useApi, type Meta, type SearchHit } from "../lib/api";
import { eur } from "../lib/format";

interface Props {
  onPick: (player: string) => void;
  /** Set this to find clubs as well as players. */
  onClub?: (club: string) => void;
  placeholder?: string;
  label?: string;
  className?: string;
}

const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

/** Typeahead over /players, and clubs when asked for: accent-insensitive, keyboard navigable (arrows, Enter, Escape). */
export default function PlayerSearch({ onPick, onClub, placeholder = "Search players", label = "Search players", className = "" }: Props) {
  const [q, setQ] = useState("");
  const [found, setHits] = useState<SearchHit[]>([]);
  const all = useApi<Meta>(onClub ? url("/meta") : null).data?.clubs ?? [], typed = plain(q);
  const clubs = typed.length < 2 ? [] : all.filter((c) => plain(c).split(" ").some((_, i, ws) => ws.slice(i).join(" ").startsWith(typed))).slice(0, 3);
  const hits = [...clubs.map((c) => ({ name: c, sub: "Club", go: () => onClub?.(c) })), ...found.map((h) => ({ name: h.player, sub: `${h.squad} · ${eur(h.actual_value_m)}`, go: () => onPick(h.player) }))];
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [none, setNone] = useState("");                      // why the list is empty; a silent box looks broken
  const listId = useId();
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    window.clearTimeout(timer.current);
    setNone("");
    if (q.trim().length < 2) { setHits([]); return; }
    let live = true;
    timer.current = window.setTimeout(() => {
      getJson<SearchHit[]>(url("/players", { q: q.trim(), limit: 8 }))
        .then((h) => { if (live) { setHits(h); setActive(0); setOpen(true); if (!h.length) setNone(`No player called "${q.trim()}" in the top five leagues.`); } })
        .catch(() => { if (live) { setHits([]); setOpen(true); setNone("Search isn't answering. Try again in a few seconds."); } });
    }, 180);
    return () => { live = false; };
  }, [q]);

  const pick = (h: (typeof hits)[number]) => { h.go(); setQ(""); setHits([]); setOpen(false); };

  return (
    <div className={`search ${className}`}>
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="5" fill="none" stroke="#0E1424" strokeWidth="1.8" /><path d="M11 11l3 3" stroke="#0E1424" strokeWidth="1.8" /></svg>
      <label className="sr-only" htmlFor={`${listId}-in`}>{label}</label>
      <input
        id={`${listId}-in`}
        role="combobox"
        aria-expanded={open && hits.length > 0}
        aria-controls={listId}
        aria-activedescendant={open && hits[active] ? `${listId}-${active}` : undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={q}
        onChange={(e) => setQ(e.target.value)}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
          else if (e.key === "Enter" && hits[active]) { e.preventDefault(); pick(hits[active]); }
          else if (e.key === "Escape") setOpen(false);
        }}
      />
      <div role="status" className={open && none && !clubs.length ? "search-none" : "sr-only"}>{open && !clubs.length ? none : ""}</div>
      {open && hits.length > 0 && (
        <ul id={listId} role="listbox">
          {hits.map((h, i) => (
            <li key={`${h.sub === "Club"}${h.name}`} id={`${listId}-${i}`} role="option" aria-selected={i === active}
                onMouseDown={(e) => { e.preventDefault(); pick(h); }}>
              <span>{h.name}</span>
              <small>{h.sub}</small>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
