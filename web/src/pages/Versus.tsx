import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { call, CallError } from "../lib/account";
import { ORDER } from "../lib/games";
import { guestName, keepGuestName, LENGTHS, outcome, POINTS_RULE, RULES, seats, yourTurn, type Matches, type MatchRow } from "../lib/match";
import { GAMES, type GameKey } from "../lib/nav";
import { useGames } from "../lib/useGames";
import { newMatch } from "../lib/useMatch";
import PageHeader from "../components/PageHeader";
import PlayerBar from "../components/PlayerBar";

const day = (at: string | number) => new Date(at).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
const n = (x: number) => x.toLocaleString("en-GB");

/** Someone's matches and records; null for a guest or while loading. Read again when the page comes back into view. */
export function useMatches(token: string | undefined, onExpired: () => void) {
  const [data, setData] = useState<Matches | null>(null), [err, setErr] = useState("");
  const read = useCallback(async () => {
    if (!token) { setData(null); return; }
    try { setData(await call<Matches>("/game/matches", token)); setErr(""); } catch (e) { if (e instanceof CallError && e.status === 401) onExpired(); else setErr((e as Error).message); }
  }, [token]);      // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    void read();
    const back = () => { if (document.visibilityState === "visible") void read(); };
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, [read]);
  return { data, err, read };
}

/** Pick a game, pick a friend, play. */
export default function Versus() {
  const g = useGames(), nav = useNavigate(), [sp, setSp] = useSearchParams(), asked = sp.get("game") as GameKey | null, game = asked && asked in GAMES ? asked : "duel", token = g.account?.token;
  const { data, err: trouble, read } = useMatches(token, () => { g.setAccount(null); g.setNotice("You've been logged out. Log in again to see your matches."); });
  const [name, setName] = useState(guestName), [length, setLength] = useState(LENGTHS[0]), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const make = async (friend?: string) => {
    if (busy) return;
    setBusy(true); setErr("");
    try { const id = await newMatch(game, token, { ...(friend ? { friend } : token ? {} : { name }), ...(game === "curler" && { rounds: length }) }); if (!token) keepGuestName(name.trim()); nav(`/play/1v1/${id}`); } catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  const turn = data?.open.filter(yourTurn) ?? [], theirs = data?.open.filter((m) => !yourTurn(m)) ?? [], here = token ? [] : seats().slice(0, 5);
  return (
    <>
      <PageHeader eyebrow="Play a friend" title="1v1" tone="night" motif="halfway" finding={`Same questions, same clock. ${POINTS_RULE}`} />
      <PlayerBar g={g} />
      {trouble && <div className="notice" role="alert">{trouble} <button type="button" className="link-btn" onClick={() => void read()}>Try again</button></div>}
      <YourTurn rows={turn} />
      <section className="card versus-new">
        <h2>Pick a game</h2>
        <div className="versus-games" role="radiogroup" aria-label="Game">
          {ORDER.map((k) => <label key={k} className={k === game ? "on" : ""}><input type="radio" name="game" value={k} checked={k === game} onChange={() => setSp({ game: k }, { replace: true })} /><strong>{GAMES[k].name}</strong><small>{GAMES[k].ask}</small></label>)}
        </div>
        {game === "curler" && <>
          <h2>How many rounds?</h2>
          <div className="seg versus-length" role="group" aria-label="Rounds">{LENGTHS.map((k) => <button key={k} type="button" aria-pressed={k === length} className={k === length ? "on" : ""} onClick={() => setLength(k)}>{k} rounds</button>)}</div>
        </>}
        <p>{RULES[game](length)}{game === "curler" && ` That's ${length} minutes at most, plus a few seconds between rounds.`}</p>
        <h2>Pick a friend</h2>
        <form className="versus-link" onSubmit={(e) => { e.preventDefault(); void make(); }}>
          {!token && <label className="field">Your name<input type="text" autoComplete="nickname" autoCapitalize="none" spellCheck={false} maxLength={20} minLength={3} required value={name} onChange={(e) => setName(e.target.value)} /></label>}
          <button type="submit" className="btn orange" disabled={busy}>Get a link to send</button>
          <span className="muted">Works with anyone. They don't need an account.</span>
        </form>
        {err && <div className="notice" role="alert">{err}</div>}
        {data && data.rivals.length > 0 && (
          <ul className="versus-friends">{data.rivals.map((r) => (
            <li key={r.name}><div><b>{r.name}</b><small>{r.won + r.drew + r.lost ? `You ${r.won}, ${r.name} ${r.lost}${r.drew ? `, ${r.drew} ${r.drew === 1 ? "draw" : "draws"}` : ""}` : "Not played yet"}</small></div><button type="button" className="btn-sm primary" disabled={busy} onClick={() => make(r.name)}>Challenge</button></li>
          ))}</ul>
        )}
        {data && !data.rivals.length && <p className="muted">Your friends will be listed here, with your record against each. <Link to="/play">Add friends on the Play page</Link></p>}
        {!token && <p className="muted"><button type="button" className="link-btn" onClick={() => g.setLogin(true)}>Log in or sign up</button> to challenge friends by name and keep your record against each.</p>}
      </section>
      {theirs.length > 0 && <List title="Still open" rows={theirs} text={(m) => (m.rival ? (m.mine === null ? "Not started" : `You got ${n(m.mine)}. Waiting for ${m.rival}`) : `You got ${n(m.mine!)}. Nobody has taken the challenge yet`)} />}
      {data && data.recent.length > 0 && <List title="Last results" rows={data.recent} text={(m) => `${{ W: "Won", D: "Drew", L: "Lost" }[outcome(m.mine!, m.theirs!)]} ${n(m.mine!)}–${n(m.theirs!)}`} />}
      {here.length > 0 && <section className="card"><h2>Your last matches on this device</h2><ul className="versus-list">{here.map((s) => <li key={s.id}><Link to={`/play/1v1/${s.id}`}><b>{GAMES[s.game]?.name}</b><span>{day(s.at)}</span></Link></li>)}</ul></section>}
    </>
  );
}

const List = ({ title, rows, text }: { title: string; rows: MatchRow[]; text: (m: MatchRow) => string }) => (
  <section className="card"><h2>{title}</h2><ul className="versus-list">{rows.map((m) => <li key={m.id}><Link to={`/play/1v1/${m.id}`}><b>{GAMES[m.game].name}{m.rival ? `, ${m.rival}` : ""}</b><span>{text(m)}</span><small>{day(m.at)}</small></Link></li>)}</ul></section>
);

/** Challenges waiting for an answer. Also on the page with all games. */
export function YourTurn({ rows }: { rows: MatchRow[] }) {
  if (!rows.length) return null;
  return (
    <section className="card versus-turn" aria-label="Your turn">
      <h2>{rows.length === 1 ? "A challenge is waiting" : `${rows.length} challenges are waiting`}</h2>
      <ul className="versus-list">{rows.map((m) => <li key={m.id}><Link to={`/play/1v1/${m.id}`}><b>{m.rival}, {GAMES[m.game].name}</b><span>{m.theirs !== null ? `${m.rival} has played. Beat them` : "Play"} →</span></Link></li>)}</ul>
    </section>
  );
}
