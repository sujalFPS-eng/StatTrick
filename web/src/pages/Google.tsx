import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { call, loadAccount, storeAccount, type Account } from "../lib/account";
import { takeTrip, type Answer, type Trip } from "../lib/google";
import { BoardTick } from "../components/Leaderboard";
import PageHeader from "../components/PageHeader";
import { Skeleton } from "../components/Status";

interface Return { trip: Trip; ticket?: string }
async function finish(): Promise<Return> {
  const q = new URLSearchParams(window.location.search), trip = takeTrip(q.get("state")), code = q.get("code");
  window.history.replaceState(window.history.state, "", window.location.pathname);          // the code has done its job: keep it out of the history
  if (q.get("error")) throw new Error(q.get("error") === "access_denied" ? "You didn't finish signing in with Google. Nothing has changed." : "Google couldn't sign you in. Try again.");
  if (!trip || !code) throw new Error("This sign-in didn't start here, or it is already used. Start again from the games.");
  const body = { code, verifier: trip.verifier, nonce: trip.nonce };
  if (trip.way === "connect") { await call("/game/google/connect", loadAccount()?.token, body); return { trip }; }
  const r = await call<Answer>("/game/google", null, body);
  if ("ticket" in r) return { trip, ticket: r.ticket };
  storeAccount(r);
  return { trip };
}
let once: { job: Promise<Return> } | null = null;        // a code works once, and React may start this page twice

/** Where Google sends people back to: straight on for a known player, a name to pick for a new one. */
export default function Google() {
  const nav = useNavigate(), [trip, setTrip] = useState<Trip | null>(null), [ticket, setTicket] = useState(""), [name, setName] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState(""), [board, setBoard] = useState(true);
  useEffect(() => {
    let live = true;
    if (window.location.search || !once) once = { job: finish() };
    once.job.then((r) => {
      if (!live) return;
      setTrip(r.trip);
      if (r.ticket) { setTicket(r.ticket); return; }
      nav(r.trip.from, { replace: true });
    }).catch((e) => { if (live) setErr((e as Error).message); });
    return () => { live = false; };
  }, [nav]);
  const create = async () => {
    if (busy) return;
    setBusy(true); setErr("");
    try { storeAccount(await call<Account>("/game/google/name", null, { ticket, name, board })); nav(trip!.from, { replace: true }); } catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  if (!ticket) return err ? <PageHeader title="Not signed in" finding={err} actions={<Link className="btn orange" to="/play">Back to the games</Link>} /> : <Skeleton what="Signing you in" />;
  return (
    <>
      <PageHeader title="Pick your player name" tone="white" finding="Your friends see this name. We don't keep your real name or your email." />
      <section className="card">
        <form className="acct-form" onSubmit={(e) => { e.preventDefault(); void create(); }}>
          <label className="field">Name<input type="text" name="username" autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={20} required autoFocus value={name} onChange={(e) => setName(e.target.value)} /><small>3 to 20 letters, numbers or underscores.</small></label>
          <BoardTick on={board} onChange={setBoard} />
          {err && <div className="notice" role="alert">{err}</div>}
          <div className="goal-acts"><button type="submit" className="btn" disabled={busy}>Start playing</button></div>
          <p className="small">Already have a StatTrick name and password? <Link to="/play">Log in with those</Link>, then connect Google under "Your code and account".</p>
        </form>
      </section>
    </>
  );
}
