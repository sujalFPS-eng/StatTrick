/* A 1v1 match on screen: asks the server for news and keeps the clock both players share. */
import { useCallback, useEffect, useRef, useState } from "react";
import { call, CallError } from "./account";
import { count } from "./count";
import { keepSeat, keyOf, type Card, type View } from "./match";
import type { GameKey } from "./nav";

/** A new match. Returns its id. */
export async function newMatch(game: GameKey, token: string | null | undefined, who: { name?: string; friend?: string; rounds?: number }): Promise<string> {
  const r = await call<{ id: string; key: string }>("/game/match/new", token, { game, ...who });
  keepSeat(r.id, r.key, game);
  return r.id;
}

/* ---------- a match on screen ---------- */
const REST = 10 * 60_000;                         // how long a finished match keeps asking for a rematch
export function useMatch(id: string) {
  const [key, setKey] = useState(() => keyOf(id)), [view, setView] = useState<View | Card | null>(null), [error, setError] = useState<CallError | null>(null), [lost, setLost] = useState(false), [again, setAgain] = useState(0);
  const latest = useRef<View | null>(null), offset = useRef(-Infinity);
  const take = useCallback((v: View | Card) => {
    if (v.phase === "card") { setView(v); return; }
    // the answer was already on its way when we got it, so the largest difference seen is the closest to the truth
    offset.current = Math.max(offset.current, v.now - Date.now() / 1000);
    if (latest.current && latest.current.id === v.id && v.now < latest.current.now) return;                        // answers can overtake each other
    if (v.phase === "over" && latest.current && latest.current.phase !== "over") count("game:1v1");                 // not on opening an old one
    latest.current = v; setView(v);
  }, []);
  /** The server's clock, in seconds. */
  const now = useCallback(() => Date.now() / 1000 + (offset.current === -Infinity ? 0 : offset.current), []);
  useEffect(() => {
    let live = true, stop = new AbortController(), fails = 0, wake: (() => void) | null = null;
    const nap = (ms: number) => new Promise<void>((ok) => { const t = window.setTimeout(ok, ms); wake = () => { clearTimeout(t); ok(); }; });
    const began = Date.now();
    latest.current = null;
    (async () => {
      while (live) {
        const v = latest.current, done = v?.phase === "over" || v?.phase === "waiting";
        if (done && (document.hidden || Date.now() - began > REST)) { await nap(3_600_000); continue; }
        const mine = stop;
        try {
          const r = await call<View | Card>("/game/match/state", null, { id, key, after: v?.v ?? 0, at: v?.now ?? 0, away: document.hidden }, mine.signal, 25_000);
          if (!live) return;
          fails = 0; setLost(false); setError(null); take(r);
          if (r.phase === "card") return;
        } catch (e) {
          if (!live) return;
          if (mine.signal.aborted) continue;                // the page was hidden or shown: ask again with that
          if (e instanceof CallError && e.status >= 400 && e.status < 500 && e.status !== 429) { setError(e); return; }
          if (++fails > 1) setLost(true);
          await nap(Math.min(6000, 700 * 2 ** (fails - 1)));
        }
      }
    })();
    const flip = () => { const old = stop; stop = new AbortController(); old.abort(); wake?.(); };
    document.addEventListener("visibilitychange", flip);
    return () => { live = false; document.removeEventListener("visibilitychange", flip); stop.abort(); wake?.(); };
  }, [id, key, again, take]);
  const send = useCallback(async (path: "start" | "move", body: object = {}) => { take(await call<View>(`/game/match/${path}`, null, { id, key, ...body })); }, [id, key, take]);
  return {
    view, error, /** No connection for a moment; the match goes on. */ lost, now, key, send,
    /** After taking a seat. */ sit: (k: string, game: GameKey) => { keepSeat(id, k, game); setKey(k); },
    reload: () => { setError(null); setAgain((x) => x + 1); },
  };
}

/** Draws again when the server's clock reaches `at`. */
export function useWake(at: number | null | undefined, now: () => number) {
  const [, set] = useState(0);
  useEffect(() => {
    if (at == null) return;
    const id = window.setTimeout(() => set((x) => x + 1), Math.max(0, (at - now()) * 1000) + 5);
    return () => clearTimeout(id);
  }, [at, now]);
}
/** Whole seconds until `at`, going down on screen. */
export function useSecondsTo(at: number, now: () => number): number {
  const read = useCallback(() => Math.max(0, Math.ceil(at - now())), [at, now]), [s, set] = useState(read);
  useEffect(() => { set(read()); const id = setInterval(() => set(read()), 100); return () => clearInterval(id); }, [read]);
  return s;
}
