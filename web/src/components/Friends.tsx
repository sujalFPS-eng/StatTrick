import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { call, CallError, type Account, type FriendRow, type FriendTable } from "../lib/account";
import { ORDER } from "../lib/games";
import { GAMES } from "../lib/nav";
import GoogleButton from "./GoogleButton";

const todayText = (r: FriendRow) => (r.games ? <>{r.today} <small className="muted">{r.games} of {ORDER.length} games</small></> : <span className="muted">Not yet</span>);

/** One player's points, game by game. */
function ByGame({ r }: { r: FriendRow }) {
  return (
    <table className="by-game" aria-label={`${r.name}'s points per game`}>
      <thead><tr><th scope="col">Game</th><th scope="col" className="num">Today</th><th scope="col" className="num">This week</th><th scope="col" className="num">All points</th></tr></thead>
      <tbody>{ORDER.map((k) => { const [now, week, all] = r.by[k] ?? [null, 0, 0]; return <tr key={k}><th scope="row">{GAMES[k].name}</th><td className="num">{now ?? "–"}</td><td className="num">{week}</td><td className="num">{all.toLocaleString("en-GB")}</td></tr>; })}</tbody>
      {r.run > 0 && <tfoot><tr><td colSpan={4}>Longest run in Higher or Lower: <b>{r.run} in a row</b></td></tr></tfoot>}
    </table>
  );
}

interface Props {
  account: Account | null; today: string;
  /** Changes when this browser's results have reached the account, so the table is read again. */
  synced: number;
  /** The code in a friend's link. */
  invite: string | null; onInviteDone: () => void;
  onLogin: () => void; onAccount: (a: Account) => void;
  /** The session ended on the server. */
  onExpired: () => void; onDeleted: () => void;
}
/** The friends table, how to add someone, and the account's own settings. */
export default function Friends({ account, today, synced, invite, onInviteDone, onLogin, onAccount, onExpired, onDeleted }: Props) {
  const [rows, setRows] = useState<FriendRow[] | null>(null), [ways, setWays] = useState({ password: true, google: true }), [opened, setOpened] = useState<string | null>(null), [err, setErr] = useState(""), [said, setSaid] = useState(""), [code, setCode] = useState("");
  const [busy, setBusy] = useState(false), [closing, setClosing] = useState(false), [password, setPassword] = useState(""), [leaving, setLeaving] = useState<string | null>(null);
  const token = account?.token, done = useRef(onInviteDone);
  done.current = onInviteDone;
  const fail = useCallback((e: unknown) => { if (e instanceof CallError && e.status === 401) onExpired(); else setErr((e as Error).message); }, [onExpired]);
  const read = useCallback(async () => {
    if (!token) return;
    try { const t = await call<FriendTable>(`/game/friends?today=${today}${invite ? `&invite=${encodeURIComponent(invite)}` : ""}`, token); setRows(t.rows); setWays(t); if (t.invited) done.current(); setErr(""); } catch (e) { fail(e); }
  }, [token, today, invite, fail]);
  useEffect(() => {
    void read();
    const back = () => { if (document.visibilityState === "visible") void read(); };                                   // someone may have played meanwhile
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, [read, synced]);

  if (!account) return (
    <section className="card curl-friends" aria-label="Friends">
      <h2>Play against your friends</h2>
      <p className="muted">{invite ? "A friend sent you this link. Create an account or log in to add them." : "You're playing as a guest, so your points stay on this device. With an account they follow you, and you can see how your friends did today."}</p>
      <button type="button" className="btn" onClick={onLogin}>Create account or log in</button>
    </section>
  );

  const link = `${window.location.origin}/play?friend=${account.code}`;
  const act = async (f: () => Promise<string>) => { if (busy) return; setBusy(true); setErr(""); setSaid(""); try { setSaid(await f()); } catch (e) { fail(e); } finally { setBusy(false); } };
  const add = (c: string) => act(async () => { const r = await call<{ name: string }>("/game/friends", account.token, { code: c }); setCode(""); if (c === invite) onInviteDone(); await read(); return `${r.name} is now your friend.`; });
  const share = () => act(async () => {
    const text = `Play the daily football games on StatTrick with me. My friend code is ${account.code}`;
    if (matchMedia("(pointer: coarse)").matches && navigator.share) { try { await navigator.share({ text, url: link }); return ""; } catch (e) { if ((e as Error).name === "AbortError") return ""; } }
    try { await navigator.clipboard.writeText(`${text}\n${link}`); return "Invite copied. Paste it in a chat."; } catch { return `Send them this link: ${link}`; }
  });
  // gone from the list at once; back again if the server says no
  const remove = (name: string) => act(async () => {
    const before = rows;
    setLeaving(null); setRows(rows?.filter((r) => r.name !== name) ?? null);
    try { await call("/game/friends/remove", account.token, { name }); } catch (e) { setRows(before); throw e; }
    void read();
    return `${name} is no longer your friend.`;
  });
  return (
    <section className="card curl-friends" aria-label="Friends">
      <h2>Friends</h2>
      {rows && invite && invite !== account.code && <div className="notice good">A friend sent you this link. <button type="button" className="link-btn" disabled={busy} onClick={() => add(invite)}>Add them as a friend</button></div>}
      {rows && (
        <table>
          <thead><tr><th scope="col">Player</th><th scope="col">Today</th><th scope="col" className="num">This week</th><th scope="col" className="num">All points</th></tr></thead>
          <tbody>{rows.map((r, i) => (<Fragment key={r.name}>
            <tr className={r.me ? "me" : ""}>
              <td><b>{i + 1}</b> <button type="button" className="link-btn" aria-expanded={opened === r.name} onClick={() => setOpened(opened === r.name ? null : r.name)}>{r.name}</button>{r.me && " (you)"}{!r.me && <button type="button" className="icon-btn" aria-label={`Remove ${r.name}`} onClick={() => setLeaving(r.name)}>✕</button>}</td>
              <td>{todayText(r)}</td><td className="num">{r.week}</td><td className="num">{r.total.toLocaleString("en-GB")}</td>
            </tr>
            {opened === r.name && <tr className="by-row"><td colSpan={4}><ByGame r={r} /></td></tr>}</Fragment>))}</tbody>
        </table>
      )}
      {rows && rows.length > 1 && !opened && <p className="muted small">Tap a name to see their points in each game.</p>}
      {leaving && <div className="notice">Remove {leaving}? You'll no longer see each other's scores. <button type="button" className="link-btn" disabled={busy} onClick={() => remove(leaving)}>Remove</button> <button type="button" className="link-btn" onClick={() => setLeaving(null)}>Keep</button></div>}
      {rows?.length === 1 && <p className="muted">No friends here yet. Send your invite, or type a friend's code. This week counts the daily games from Monday to Sunday.</p>}
      <div className="curl-add">
        <button type="button" className="btn" disabled={busy} onClick={share}>Invite a friend</button>
        <form onSubmit={(e) => { e.preventDefault(); if (code.trim()) void add(code); }}>
          <label className="sr-only" htmlFor="friend-code">A friend's code</label>
          <input id="friend-code" placeholder="Friend's code" autoComplete="off" autoCapitalize="characters" spellCheck={false} maxLength={20} value={code} onChange={(e) => setCode(e.target.value)} />
          <button type="submit" className="btn ghost" disabled={busy || !code.trim()}>Add</button>
        </form>
      </div>
      <div role="status">{said}</div>
      {err && <div className="notice" role="alert">{err} <button type="button" className="link-btn" onClick={() => void read()}>Try again</button></div>}
      <details>
        <summary>Your code and account</summary>
        <p>Your code is <b>{account.code}</b>. Anyone who has it can add you. <button type="button" className="link-btn" disabled={busy} onClick={() => act(async () => { const r = await call<{ code: string }>("/game/friends/code", account.token, {}); onAccount({ ...account, code: r.code }); return "You have a new code. The old one no longer works."; })}>Get a new code</button></p>
        {ways.google ? <p>You can log in with Google{ways.password ? " or your password" : ""}.</p> : rows && <><p>Connect Google and you can still get in if you forget your password.</p><GoogleButton way="connect" onError={setErr} /></>}
        {closing ? (
          <form onSubmit={(e) => { e.preventDefault(); void act(async () => { await call("/game/close-account", account.token, { password }); onDeleted(); return ""; }); }}>
            <p>This deletes your account, points and friends for good. Type your {ways.password ? "password" : "player name"} to confirm.</p>
            <input type={ways.password ? "password" : "text"} aria-label={ways.password ? "Your password" : "Your player name"} autoComplete={ways.password ? "current-password" : "off"} required value={password} onChange={(e) => setPassword(e.target.value)} />
            <button type="submit" className="btn ghost" disabled={busy}>Delete my account</button> <button type="button" className="link-btn" onClick={() => { setClosing(false); setPassword(""); }}>Keep it</button>
          </form>
        ) : <p className="close-account"><button type="button" className="link-btn" onClick={() => setClosing(true)}>Delete my account</button></p>}
      </details>
    </section>
  );
}
