import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { call, CallError, type Account, type Board, type BoardRow } from "../lib/account";
import { COUNTRIES, countryName } from "../lib/countries";

const FEW = 10, n = (x: number) => x.toLocaleString("en-GB");
const nth = (x: number) => `${n(x)}${x % 100 > 10 && x % 100 < 14 ? "th" : ["th", "st", "nd", "rd"][x % 10] ?? "th"}`;
/** Where this many points would come on this board. */
const wouldBe = (b: Board, points: number) => nth(1 + b.rows.filter((r) => r.points > points).length);

/** The way to the leaderboard from the top of the page: who leads the world this week, and what that means for whoever is looking. */
export function BoardStrip({ board, account, points }: { /** The world, this week; null while loading. */ board: Board | null; account: Account | null; /** This browser's points today. */ points: number }) {
  const first = board?.rows[0], me = board?.me;
  const lead = !board ? "This week, everyone who plays" : first ? `${first.name} leads this week with ${n(first.points)} points` : "First place is free this week";
  const you = !board ? "" : me ? (me.place ? `You're ${nth(me.place)}` : "Play a game to get on it") : points ? `Your ${n(points)} points today would put you ${wouldBe(board, points)}` : account ? "You're not on it yet" : first ? "Play and take their place" : "Play and take it";
  return <Link className="board-strip" to="/play#leaderboard" onClick={() => document.getElementById("leaderboard")?.scrollIntoView({ block: "start" })}><b>World leaderboard</b><span>{lead}</span>{you && <span className="you">{you} →</span>}</Link>;
}

/** For a new player: on the leaderboard from the start, unless they'd rather not. */
export function BoardTick({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  return <label className="check board-tick"><input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} /><span>Show me on the world leaderboard<small>Everyone can then see your player name and points. You can leave at any time.</small></span></label>;
}

function CountrySelect({ id, value, onChange, none }: { id: string; value: string; onChange: (c: string) => void; /** What picking no country is called, where that is allowed. */ none?: string }) {
  return <select id={id} value={value} onChange={(e) => onChange(e.target.value)}><option value="" disabled={!none}>{none ?? "Pick a country"}</option>{COUNTRIES.map(([c, name]) => <option key={c} value={c}>{name}</option>)}</select>;
}

interface Props {
  account: Account | null; today: string;
  /** Changes when this browser's results have reached the account. */ synced: number;
  /** This browser's points today. */ points: number; /** Told what the world board of this week says. */ onWorld: (b: Board) => void;
  onLogin: () => void; /** The session ended on the server. */ onExpired: () => void;
}
/** Everyone who is on it, worldwide or in one country. Being on it is a choice: it makes a player's name public. */
export default function Leaderboard({ account, today, synced, points, onWorld, onLogin, onExpired }: Props) {
  const [where, setWhere] = useState<"world" | "country">("world"), [period, setPeriod] = useState<"week" | "all">("week"), [picked, setPicked] = useState("");
  const [got, setGot] = useState<{ key: string; board: Board } | null>(null), [all, setAll] = useState(false), [err, setErr] = useState(""), [said, setSaid] = useState("");
  const [home, setHome] = useState(""), [moving, setMoving] = useState(false), [busy, setBusy] = useState(false);
  const token = account?.token, me = account ? got?.board.me ?? null : null, country = where === "world" ? "" : picked || me?.country || "", waiting = where === "country" && !country, key = `${period} ${country}`;
  const fail = useCallback((e: unknown) => { if (e instanceof CallError && e.status === 401) onExpired(); else setErr((e as Error).message); }, []);      // eslint-disable-line react-hooks/exhaustive-deps
  const read = useCallback(async (signal?: AbortSignal) => {
    if (waiting) return;
    try { const board = await call<Board>(`/game/board?today=${today}&period=${period}${country ? `&country=${country}` : ""}`, token, undefined, signal); if (!signal?.aborted) { setGot({ key, board }); setErr(""); if (key === "week ") onWorld(board); } } catch (e) { if (!signal?.aborted) fail(e); }
  }, [token, today, period, country, waiting, key, fail, onWorld]);
  useEffect(() => { const c = new AbortController(); void read(c.signal); return () => c.abort(); }, [read, synced]);

  const box = useRef<HTMLElement>(null), ready = !!got;
  useEffect(() => { if (ready && window.location.hash === "#leaderboard") box.current?.scrollIntoView({ block: "start" }); }, [ready]);          // sent here from the end of a game

  const world = got?.key === "week " ? got.board : null;
  const act = async (f: () => Promise<string>) => { if (busy) return; setBusy(true); setErr(""); setSaid(""); try { const text = await f(); await read(); setSaid(text); } catch (e) { fail(e); } finally { setBusy(false); } };
  const join = () => act(async () => { await call("/game/board/join", token, { country: home }); setMoving(false); setPicked(""); return me ? "Your country is changed." : "You're on the leaderboard."; });
  const leave = () => act(async () => { await call("/game/board/leave", token, {}); setMoving(false); setPicked(""); setHome(""); return "You're off the leaderboard. Your points and friends are still here."; });

  const board = !waiting && got?.key === key ? got.board : null, rows = board?.rows ?? [], shown = all ? rows : rows.slice(0, FEW), mine = board?.me?.place && !shown.some((r) => r.me) ? board.me : null, nobody = country ? `Nobody from ${countryName(country)}` : "Nobody";
  const line = (r: Omit<BoardRow, "me"> & { me: boolean }) => (
    <tr key={r.name} className={r.me ? "me" : ""}>
      <td className="num">{r.place}</td><td>{r.name}{r.me && " (you)"}{!country && <small className="muted">{r.country && countryName(r.country)}</small>}</td><td className="num">{n(r.points)}</td>
    </tr>
  );
  const pick = (
    <form onSubmit={(e) => { e.preventDefault(); void join(); }}>
      <label htmlFor="board-home">Your country</label>
      <CountrySelect id="board-home" value={home} onChange={setHome} none="Not shown" />
      <button type="submit" className="btn" disabled={busy}>{moving ? "Save" : "Join the leaderboard"}</button>
      {moving && <button type="button" className="link-btn" onClick={() => setMoving(false)}>Cancel</button>}
    </form>
  );
  return (
    <section ref={box} className="card board" id="leaderboard" aria-label="Leaderboard">
      <h2>World leaderboard</h2>
      <p>Players from all over the world, not just your friends.</p>
      <div className="board-pick">
        <div className="seg" role="group" aria-label="Where">
          <button type="button" className={where === "world" ? "on" : ""} aria-pressed={where === "world"} onClick={() => { setWhere("world"); setAll(false); }}>Worldwide</button>
          <button type="button" className={where === "country" ? "on" : ""} aria-pressed={where === "country"} onClick={() => { setWhere("country"); setPicked(""); setAll(false); }}>{country || me?.country ? countryName(country || me!.country) : "By country"}</button>
        </div>
        <div className="seg" role="group" aria-label="When">
          {(["week", "all"] as const).map((p) => <button key={p} type="button" className={period === p ? "on" : ""} aria-pressed={period === p} onClick={() => { setPeriod(p); setAll(false); }}>{p === "week" ? "This week" : "All time"}</button>)}
        </div>
        {where === "country" && <div className="board-country"><label className="sr-only" htmlFor="board-country">Country to show</label><CountrySelect id="board-country" value={country} onChange={(c) => { setPicked(c); setAll(false); }} /></div>}
      </div>
      {!account && <div className="board-join"><p>{points > 0 && world ? `Your ${n(points)} points today would put you ${wouldBe(world, points)} in the world this week. Create a free account to take your place.` : "Create a free account and your points count here too."}</p><button type="button" className="btn" onClick={onLogin}>Create account or log in</button></div>}
      {account && got && !me && <div className="board-join"><p>You're not on it yet. If you join, everyone can see your player name, your points and, if you pick one, your country. You can leave at any time.</p>{pick}</div>}
      {rows.length > 0 && (
        <table>
          <thead><tr><th scope="col" className="num">Place</th><th scope="col">Player</th><th scope="col" className="num">Points</th></tr></thead>
          <tbody>{shown.map(line)}{mine && <>{mine.place! > shown.length + 1 && <tr className="gap" aria-hidden="true"><td colSpan={3}>…</td></tr>}{line({ ...mine, place: mine.place!, name: account!.name, me: true })}</>}</tbody>
        </table>
      )}
      {rows.length > FEW && <button type="button" className="btn ghost" onClick={() => setAll(!all)}>{all ? `Show the top ${FEW}` : `Show the top ${rows.length}`}</button>}
      {board && !rows.length && <p>{nobody} has points on the leaderboard yet{period === "week" ? " this week" : ""}. {me && (!country || country === me.country) ? "Play one of today's games and first place is yours." : "First place is free."}</p>}
      {board?.me && !board.me.place && rows.length > 0 && (!country || country === me?.country) && <p>You have no points {period === "week" ? "this week" : "here"} yet. Play one of today's games to get on.</p>}
      {waiting && <p className="muted">Pick a country to see its best players.</p>}
      {!board && !waiting && !err && <p className="muted" role="status">Loading the leaderboard</p>}
      <p className="muted small">Counts the four daily games, played solo on their own day: up to 100 points each. 1v1 matches, older puzzles and days before you signed up don't count. A new week starts on Monday.</p>
      <div role="status">{said}</div>
      {err && <div className="notice" role="alert">{err} <button type="button" className="link-btn" onClick={() => void read()}>Try again</button></div>}
      {me && (moving ? <div className="board-join">{pick}</div> : <p className="board-own"><span>{me.country ? <>You play for <b>{countryName(me.country)}</b>.</> : "Add your country to be on its board too."}</span> <button type="button" className="link-btn" onClick={() => { setHome(me.country); setMoving(true); }}>{me.country ? "Change country" : "Add your country"}</button> <button type="button" className="link-btn" disabled={busy} onClick={leave}>Leave the leaderboard</button></p>)}
    </section>
  );
}
