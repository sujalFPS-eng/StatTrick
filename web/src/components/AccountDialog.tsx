import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { call, type Account } from "../lib/account";
import GoogleButton from "./GoogleButton";
import { BoardTick } from "./Leaderboard";

interface Props { /** Opened from a friend's link. */ invited: boolean; onDone: (a: Account) => void; onClose: () => void }
/** Sign up or log in: with Google, or with a name and a password. */
export default function AccountDialog({ invited, onDone, onClose }: Props) {
  const box = useRef<HTMLDialogElement>(null), [fresh, setFresh] = useState(true), [name, setName] = useState(""), [password, setPassword] = useState("");
  const [show, setShow] = useState(false), [busy, setBusy] = useState(false), [err, setErr] = useState(""), [board, setBoard] = useState(true);
  useEffect(() => { box.current?.showModal(); }, []);
  const go = async () => {
    if (busy) return;
    setBusy(true); setErr("");
    try { onDone(await call<Account>(fresh ? "/game/signup" : "/game/login", null, { name, password, ...(fresh && { board }) })); } catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  return (
    <dialog ref={box} className="goal acct" aria-labelledby="acct-title" onCancel={(e) => { e.preventDefault(); onClose(); }}>
      <form className="acct-form" onSubmit={(e) => { e.preventDefault(); void go(); }}>
        <h2 id="acct-title">{fresh ? "Create your account" : "Log in"}</h2>
        <p>{invited ? "A friend invited you to play. " : ""}{fresh ? "Keep your points on every device and see how your friends did. What you've played as a guest comes with you." : "Your points and friends are waiting."}</p>
        <GoogleButton way="in" onError={setErr} />
        <label className="field">Name<input type="text" name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} maxLength={20} required value={name} onChange={(e) => setName(e.target.value)} />{fresh && <small>3 to 20 letters, numbers or underscores. Your friends see it.</small>}</label>
        <label className="field">Password<input type={show ? "text" : "password"} name="password" autoComplete={fresh ? "new-password" : "current-password"} minLength={fresh ? 8 : undefined} maxLength={200} required value={password} onChange={(e) => setPassword(e.target.value)} />{fresh && <small>At least 8 characters. We don't ask for an email, so we can't reset a forgotten password.</small>}</label>
        <label className="check"><input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} />Show password</label>
        {fresh && <BoardTick on={board} onChange={setBoard} />}
        {err && <div className="notice" role="alert">{err}</div>}
        <div className="goal-acts">
          <button type="submit" className="btn" disabled={busy}>{fresh ? "Create account" : "Log in"}</button>
          <button type="button" className="btn ghost" onClick={onClose}>Play as a guest</button>
        </div>
        <button type="button" className="link-btn" onClick={() => { setFresh(!fresh); setErr(""); }}>{fresh ? "I already have an account" : "I'm new, create an account"}</button>
        <p className="small">You stay logged in on this browser, except in a private tab. <Link to="/privacy">What we keep about you</Link></p>
      </form>
    </dialog>
  );
}
