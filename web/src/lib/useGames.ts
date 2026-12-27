import { useCallback, useEffect, useRef, useState } from "react";
import { call, CallError, endLogin, forgetKept, keepLogin, keptLogin, loadAccount, KEY as ACCOUNT_KEY, merged, storeAccount, type Account } from "./account";
import { EMPTY, isoDay, load, store, total, type Result as CurlerResult, type Save } from "./curler";
import { loadPlays, NO_PLAYS, playKey, playTotal, storePlays, type Plays, type Result } from "./games";
import { forgetSeats } from "./match";
import type { GameKey } from "./nav";

/** The device's own calendar day; moves on by itself when midnight passes. */
export function useToday(): string {
  const [d, set] = useState(() => isoDay(new Date()));
  useEffect(() => { const id = setInterval(() => set(isoDay(new Date())), 1000); return () => clearInterval(id); }, []);
  return d;
}

/** The value once it has stood still for two seconds: a record run goes up with every tap, and one message is enough. */
function useSettled(v: number): number {
  const [d, set] = useState(v);
  useEffect(() => { const id = setTimeout(() => set(v), 2000); return () => clearTimeout(id); }, [v]);
  return d;
}

export type Games = ReturnType<typeof useGames>;
/** Everything a game page shares: results in this browser, who is logged in, and the two kept the same. */
export function useGames() {
  const [save, setSave] = useState<Save>(load), [plays, setPlays] = useState<Plays>(loadPlays), [kept, setKept] = useState(true);
  const keep = useCallback((f: (s: Save) => Save) => setSave((s) => { const n = f(s); setKept(store(n)); return n; }), []);
  const keepPlays = useCallback((f: (p: Plays) => Plays) => setPlays((p) => { const n = f(p); setKept(storePlays(n)); return n; }), []);
  const [account, set] = useState<Account | null>(loadAccount), [synced, setSynced] = useState(0), [trouble, setTrouble] = useState(false), [notice, setNotice] = useState(""), [again, setAgain] = useState(0), [login, setLogin] = useState(false);
  const setAccount = useCallback((a: Account | null) => { storeAccount(a); set(a); if (!a) { forgetKept(); setTrouble(false); } }, []);
  const token = account?.token, held = useRef(token), known = useRef(new Set<string>()), latest = useRef({ save, plays }), record = useSettled(plays.best), finished = Object.keys(save.results).length + Object.keys(plays.results).length;
  latest.current = { save, plays }; held.current = token;
  useEffect(() => {
    if (token) { keepLogin(token); return; }
    let live = true;
    keptLogin().then((a) => { if (live && a && !held.current && !loadAccount()) setAccount(a); });
    return () => { live = false; };
  }, [token, setAccount]);
  // logged in or out in another tab
  useEffect(() => {
    let id = 0;
    const read = () => {
      const a = loadAccount();
      if (a?.token === held.current) return;
      setSave(load()); setPlays(loadPlays()); set(a); setNotice("");           // results too: they may be someone else's now
    };
    const changed = (e: StorageEvent) => { if (e.key === ACCOUNT_KEY) { clearTimeout(id); id = window.setTimeout(read, 300); } };        // logging out clears the results just after
    const back = () => { if (document.visibilityState === "visible" && loadAccount()) read(); };           // a phone tells a sleeping tab nothing
    addEventListener("storage", changed); document.addEventListener("visibilitychange", back);
    return () => { clearTimeout(id); removeEventListener("storage", changed); document.removeEventListener("visibilitychange", back); };
  }, []);
  const send = useCallback(async (t: string) => {
    const fresh = <T,>(all: Record<string, T>) => Object.fromEntries(Object.entries(all).filter(([k]) => !known.current.has(k)));      // "duel:…" and a bare date never clash
    const body = { results: fresh(latest.current.save.results), plays: fresh(latest.current.plays.results), best: Math.min(latest.current.plays.best, 5000) };
    const r = await call<{ results: Record<string, CurlerResult>; plays: Record<string, Result>; best: number }>("/game/results", t, body);
    if (held.current !== t) return;                               // logged out meanwhile
    known.current = new Set([...known.current, ...Object.keys(body.results), ...Object.keys(body.plays), ...Object.keys(r.results), ...Object.keys(r.plays)]);
    keep((s) => merged(s, r.results));
    keepPlays((p) => ({ ...p, results: { ...p.results, ...r.plays }, best: Math.max(p.best, r.best) }));
  }, [keep, keepPlays]);
  useEffect(() => { known.current = new Set(); }, [token]);
  useEffect(() => {
    if (!token) return;
    let live = true, id = 0;
    send(token).then(() => { if (live) { setTrouble(false); setSynced((n) => n + 1); } })
      .catch((e) => {
        if (!live) return;
        if (e instanceof CallError && e.status === 401) { setAccount(null); setNotice("You've been logged out. Log in again to save your points to your account."); return; }
        setTrouble(true);
        id = window.setTimeout(() => setAgain((n) => n + 1), 30_000);
      });
    return () => { live = false; clearTimeout(id); };
  }, [token, finished, record, again, send, setAccount]);
  const clear = () => { keep(() => ({ ...EMPTY, seen: true })); keepPlays(() => NO_PLAYS); forgetSeats(); };
  /** Leaves nothing of this person behind for whoever plays here next. */
  const leave = async () => {
    if (!token) return;
    try { await send(token); } catch (e) {
      if (!(e instanceof CallError && e.status === 401)) { setNotice("We can't reach your account, and logging out now could lose your last results. Try again in a few seconds."); return; }
    }
    call("/game/logout", token, {}).catch(() => undefined);
    endLogin();
    setAccount(null); clear(); setNotice("");
  };
  /** Which of a day's games are finished. */
  const done = (day: string) => new Set<GameKey>([...(save.results[day] ? ["curler" as const] : []), ...(["duel", "four", "sheet"] as const).filter((g) => plays.results[playKey(g, day)])]);
  return {
    save, keep, plays, keepPlays, kept, account, setAccount, synced, trouble, notice, setNotice, leave, clear, login, setLogin, done,
    /** Every point ever, all games. */
    points: total(save.results) + playTotal(plays),
    /** For guests; null when logged in. */
    askLogin: account ? null : () => setLogin(true),
  };
}
