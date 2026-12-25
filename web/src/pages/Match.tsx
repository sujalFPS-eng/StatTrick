import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { call, CallError } from "../lib/account";
import { dareText, guestName, keepGuestName, keepSeat, matchLink, outcome, POINTS_RULE, resultText, RULES, type Card, type Move, type Round, type View } from "../lib/match";
import { GAMES } from "../lib/nav";
import { useGames } from "../lib/useGames";
import { useMatch, useSecondsTo, useWake } from "../lib/useMatch";
import { CurlerBoard, DuelBoard, FourBoard, SheetBoard, type BoardProps } from "../components/match/Boards";
import { Detail, Reveal } from "../components/match/Review";
import PageHeader from "../components/PageHeader";
import PlayerBar from "../components/PlayerBar";
import { Skeleton } from "../components/Status";

const n = (x: number) => x.toLocaleString("en-GB");
const BOARDS: Record<View["game"], (p: BoardProps) => React.ReactNode> = { duel: DuelBoard, curler: CurlerBoard, four: FourBoard, sheet: SheetBoard };

/** One 1v1 match, from the link a friend sent to the final score. */
export default function Match() {
  const { id = "" } = useParams();
  return <Inside key={id.toUpperCase()} id={id.toUpperCase()} />;
}

function Inside({ id }: { id: string }) {
  const g = useGames(), m = useMatch(id), { view, sit, reload, key } = m, token = g.account?.token, mine = view && view.phase !== "card" ? view : null;
  // signed up or logged in after playing as a guest: the match becomes theirs
  const claimed = useRef(false), guest = !!mine?.me.guest;
  useEffect(() => {
    if (!token || !guest || claimed.current) return;
    claimed.current = true;
    call("/game/match/join", token, { id, key }).then(reload).catch(() => undefined);
  }, [token, guest, id, key, reload]);
  // the friend may arrive while this tab is in the background
  const waiting = mine?.phase === "countdown" ? `${mine.rival?.name ?? "Your friend"} is here!` : null;
  useEffect(() => { if (!waiting) return; const was = document.title; document.title = `● ${waiting}`; return () => { document.title = was; }; }, [waiting]);

  if (!view) return m.error ? <Gone text={m.error.message} g={g} /> : <Skeleton shape="chart" height={360} what="Loading the match" />;
  if (view.phase === "card") return <Challenge card={view} g={g} onSeat={(k) => sit(k, view.game)} />;
  if (m.error) return <Gone text={m.error.message} g={g} />;
  if (view.phase === "lobby") return <Lobby v={view} g={g} m={m} />;
  if (view.phase === "waiting" || view.phase === "over") return <Final v={view} g={g} m={m} />;
  return <Playing v={view} m={m} />;
}
type G = ReturnType<typeof useGames>;
type M = ReturnType<typeof useMatch>;

function Gone({ text, g }: { text: string; g: G }) {
  return <><PageHeader title="No match here" tone="white" finding={text} actions={<Link className="btn orange" to="/play/1v1">Start a new one</Link>} /><PlayerBar g={g} /></>;
}

/** What someone sees who opens a friend's link. */
function Challenge({ card, g, onSeat }: { card: Card; g: G; onSeat: (key: string) => void }) {
  const [name, setName] = useState(guestName), [busy, setBusy] = useState(false), [err, setErr] = useState(""), game = GAMES[card.game], own = g.account?.name === card.host, forMe = !card.only || g.account?.name === card.only;
  const go = async () => {
    if (busy) return;
    setBusy(true); setErr("");
    try {
      const r = await call<{ key: string }>("/game/match/join", g.account?.token, { id: card.id, name: g.account ? undefined : name });
      if (!g.account) keepGuestName(name.trim());
      onSeat(r.key);
    } catch (e) {
      if (e instanceof CallError && e.status === 401) g.setAccount(null);
      setErr((e as Error).message); setBusy(false);
    }
  };
  const shut = card.closed ? "This challenge is closed. A challenge stays open for seven days." : card.full && !g.account ? "This match already has its two players. If you're one of them, open it on the device you played on, or log in." : "";
  return (
    <>
      <PageHeader eyebrow="1v1" tone="night" motif="halfway" title={own ? `Your ${game.name} match` : `${card.host} challenges you`} finding={own ? "Carry on on this device." : `${game.name}. ${RULES[card.game](card.of)}`} />
      <PlayerBar g={g} />
      <section className="card match-join">
        {shut ? <><p>{shut}</p><Link className="btn" to="/play/1v1">Start your own match</Link></> : !forMe && !own && !card.full ? (
          <><p>This challenge is for {card.only}. {g.account ? "You're logged in with another name." : "Log in to play it."}</p>{!g.account && <button type="button" className="btn orange" onClick={() => g.setLogin(true)}>Log in</button>}</>
        ) : (
          <form className="acct-form" onSubmit={(e) => { e.preventDefault(); void go(); }}>
            {!own && <p>{POINTS_RULE} {card.played ? `${card.host} has already played, so you'll see their answers come in while you play.` : ""}</p>}
            {!g.account && <label className="field">Your name<input type="text" autoComplete="nickname" autoCapitalize="none" spellCheck={false} maxLength={20} required value={name} onChange={(e) => setName(e.target.value)} /><small>3 to 20 letters, numbers or underscores. No account needed.</small></label>}
            {err && <div className="notice" role="alert">{err}</div>}
            <div className="goal-acts"><button type="submit" className="btn orange" disabled={busy}>{own || card.full ? "Open the match" : "Accept the challenge"}</button></div>
          </form>
        )}
      </section>
    </>
  );
}

/** Copies the link with a line of text, or opens the phone's share sheet. */
function Send({ text, link, label, className = "btn orange" }: { text: string; link?: string; label: string; className?: string }) {
  const [said, setSaid] = useState("");
  const send = async () => {
    if (matchMedia("(pointer: coarse)").matches && navigator.share) { try { await navigator.share(link ? { text, url: link } : { text }); return; } catch (e) { if ((e as Error).name === "AbortError") return; } }
    try { await navigator.clipboard.writeText(link ? `${text}\n${link}` : text); setSaid("Copied. Paste it in a chat."); } catch { setSaid(`Copy this: ${link ?? text}`); }
  };
  return <><button type="button" className={className} onClick={send}>{label}</button><span role="status" className="match-said">{said}</span></>;
}

function useAct() {
  const [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const act = async (f: () => Promise<unknown>) => { if (busy) return; setBusy(true); setErr(""); try { await f(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); } };
  return { busy, err, act };
}

function Lobby({ v, g, m }: { v: View; g: G; m: M }) {
  const { busy, err, act } = useAct(), r = v.rival, game = GAMES[v.game], link = matchLink(v.id);
  const [title, text] = !r ? ["Send this link to a friend", "Keep this page open. The match starts by itself when your friend opens the link."]
    : r.started ? [`${r.name} has played. Your turn`, `You get the same questions, and you'll see ${r.name}'s answers come in while you play.`]
    : !r.joined ? [`${r.name} has your challenge`, `They'll see it on their Play page. Send them the link too, so they don't miss it. If you're both here, the match starts by itself.`]
    : [`Waiting for ${r.name}`, `They don't have the match open right now. It starts by itself as soon as they're back.`];
  return (
    <>
      <PageHeader eyebrow="1v1" tone="night" motif="halfway" title={game.name} finding={`${RULES[v.game](v.of)} ${POINTS_RULE}`} />
      <PlayerBar g={g} />
      <Lost on={m.lost} />
      <section className="card match-lobby">
        <h2>{title}</h2>
        <p>{text}</p>
        {!r?.joined && <><output className="match-link">{link.replace(/^https?:\/\//, "")}</output><div className="curl-acts"><Send text={dareText(game.name, null)} link={link} label={r ? `Send ${r.name} the link` : "Send the link"} /></div></>}
        {v.closed ? <p className="muted">This challenge is closed. A challenge stays open for seven days.</p> : r?.started ? <div className="curl-acts"><button type="button" className="btn orange" disabled={busy} onClick={() => act(() => m.send("start"))}>Play now</button></div>
          : <div className="match-solo"><div><b>Not at the same time?</b><p className="muted">Play your side now. {r?.name ?? "Your friend"} gets the same questions later, within seven days.</p></div><button type="button" className="btn ghost" disabled={busy} onClick={() => act(() => m.send("start"))}>Play my side now</button></div>}
        {err && <div className="notice" role="alert">{err}</div>}
      </section>
    </>
  );
}

const Lost = ({ on }: { on: boolean }) => (on ? <div className="notice" role="status">We've lost the connection. Trying again…</div> : null);

function Playing({ v, m }: { v: View; m: M }) {
  const { now } = m;
  useWake(v.ahead?.start, now);
  // the next question gets here just before its round: it opens on the clock, not when the server says so
  const round: Round | null = v.round ?? (v.ahead?.question && now() >= v.ahead.start ? { ...v.ahead, question: v.ahead.question, mine: null, theirs: null } : null);
  const shown = useRef({ n: -1, at: 0 }), at = round?.n ?? -1;
  if (at >= 0 && shown.current.n !== at) shown.current = { n: at, at: performance.now() - (v.round && shown.current.n === -1 && v.round.n === at ? Math.max(0, now() - v.round.start) * 1000 : 0) };       // opened halfway: the clock was already running
  const since = useCallback(() => (performance.now() - shown.current.at) / 1000, []);
  const [busy, setBusy] = useState(false), [err, setErr] = useState(""), sending = useRef(false), { send } = m;
  useEffect(() => { setErr(""); scrollTo({ top: 0 }); }, [at]);
  const play = useCallback(async (guess: Move["g"] | "pass", square?: number) => {
    if (sending.current) throw new Error("One moment…");
    sending.current = true; setBusy(true); setErr("");
    const body = { round: at, guess, square, t: Math.max(0, since()) };
    try {
      await send("move", body).catch(async (e) => {               // one more try when the line drops: the time is the one we measured
        if (!(e instanceof CallError) || (e.status !== 0 && e.status < 500)) throw e;
        await new Promise((ok) => setTimeout(ok, 400));
        await send("move", body);
      });
    } catch (e) { if (!(e instanceof CallError && e.status === 409)) setErr((e as Error).message); throw e; } finally { sending.current = false; setBusy(false); }
  }, [at, send, since]);
  const rival = v.rival?.name ?? "Your friend", Board = BOARDS[v.game];
  return (
    <div className="match">
      <Scores v={v} round={round} now={now} />
      <Lost on={m.lost} />
      {err && <div className="notice" role="alert">{err}</div>}
      {round ? <Board key={round.n} round={round} since={since} play={play} busy={busy} />
        : v.last ? <Reveal game={v.game} r={v.last} me={v.me.name} rival={rival} />
        : v.ahead && <Countdown v={v} at={v.ahead.start} now={now} />}
    </div>
  );
}

function Countdown({ v, at, now }: { v: View; at: number; now: () => number }) {
  const s = useSecondsTo(at, now);
  return (
    <section className="card night match-count" role="status">
      <p>{v.mode === "live" ? <><b>{v.me.name}</b> against <b>{v.rival?.name}</b></> : GAMES[v.game].name}</p>
      <strong key={s} aria-hidden="true">{s || "Go"}</strong>
      <p>{RULES[v.game](v.of)} {POINTS_RULE}</p>
    </section>
  );
}

/** The score on both sides, with the clock between them. Stays at the top of the screen. */
function Scores({ v, round, now }: { v: View; round: Round | null; now: () => number }) {
  const r = v.rival, t = round?.theirs, marks = t?.marks ?? "", good = marks.split("g").length - 1;
  const doing = !r ? "Plays later" : !r.started ? "Plays later" : !round ? "" : t?.done ? (v.game === "duel" ? "Has answered" : v.game === "curler" ? (good ? "Got it!" : "Passed") : "Done") : v.mode === "live" && !r.here ? "Has left"
    : !t ? "Not here yet" : v.game === "duel" ? "Thinking…" : v.game === "curler" ? (marks.length ? `${marks.length} wrong` : "Thinking…") : v.game === "four" ? `${good} of 4 groups` : `${good} of 9 squares`;
  return (
    <header className="match-score">
      <div className="side"><span>{v.me.name}</span><b key={v.me.total} className={v.me.total ? "bump" : ""}>{n(v.me.total)}</b><small>You</small></div>
      <div className="mid">
        {round ? <Timer key={round.n} round={round} now={now} /> : <b className="vs">1v1</b>}
        <small>{v.of > 1 ? <>{Math.min((round ?? v.last ?? v.ahead)!.n + 1, v.of)} of {v.of}</> : GAMES[v.game].name}</small>
        {(round ?? v.ahead)?.double && <em>{round ? "Double points" : "Next: double"}</em>}
      </div>
      <div className="side them"><span>{r?.name ?? "Your friend"}</span><b key={r?.total ?? "-"} className={r?.total ? "bump" : ""}>{r?.total == null ? "–" : n(r.total)}</b><small className={t?.done ? "done" : ""}>{doing || " "}</small></div>
    </header>
  );
}

function Timer({ round, now }: { round: Round; now: () => number }) {
  const s = useSecondsTo(round.start + round.limit, now), late = s <= Math.min(10, round.limit / 3);
  return <b className={`clock${late ? " late" : ""}`} role="timer" aria-label={`${s} seconds left`} style={{ "--left": s / round.limit } as React.CSSProperties}><span>{s >= 60 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : s}</span></b>;
}

function Final({ v, g, m }: { v: View; g: G; m: M }) {
  const nav = useNavigate(), { busy, err, act } = useAct(), rival = v.rival?.name ?? "your friend", over = v.phase === "over", them = v.rival?.final ?? 0, me = v.me.total, how = outcome(me, them), link = matchLink(v.id), game = GAMES[v.game].name;
  const again = () => act(async () => { const r = await call<{ id: string; key: string }>("/game/match/again", null, { id: v.id, key: m.key }); sitDown(r.id, r.key); });
  const sitDown = (id: string, key: string) => { keepSeat(id, key, v.game); nav(`/play/1v1/${id}`); };
  return (
    <>
      <Lost on={m.lost} />
      <section className={`card night match-final ${over ? how : ""}`}>
        <div className="eyebrow">1v1, {game}</div>
        <h1>{!over ? "Your side is played" : how === "W" ? "You win!" : how === "D" ? "It's a draw" : `${rival} wins`}</h1>
        <div className="match-result"><div><span>{v.me.name}</span><b>{n(me)}</b></div><i>–</i><div><span>{v.rival?.name ?? "Your friend"}</span><b>{over ? n(them) : "?"}</b></div></div>
        {!over && <p>{v.rival?.started ? `${rival} is playing right now. The result appears here.` : `Now it's ${v.rival ? `${rival}'s` : "your friend's"} turn, with the same questions. Come back to this page for the result.`}</p>}
        {v.next && <div className="notice good" role="status">{rival} wants to play again.</div>}
        <div className="curl-acts">
          {over ? <button type="button" className="btn orange" disabled={busy} onClick={again}>{v.next ? "Play again now" : "Rematch"}</button> : !v.rival?.started && <Send text={dareText(game, me)} link={link} label={v.rival ? `Send ${rival} the link` : "Send the link"} />}
          {over && <Send className="btn light" text={resultText(game, me, rival, them, `${window.location.host}/play/1v1`)} label="Share the result" />}
          <Link className="btn light" to="/play/1v1">Another game</Link>
        </div>
        {err && <div className="notice" role="alert">{err}</div>}
      </section>
      <PlayerBar g={g} />
      {!g.account && <div className="notice good">You played as a guest. <button type="button" className="link-btn" onClick={() => g.setLogin(true)}>Create an account</button> to keep this result and your record against each friend.</div>}
      <section className="card"><h2>{v.of > 1 ? "Round by round" : "How it went"}</h2>
        {v.of > 1 ? <ol className="match-rounds">{v.played.map((r) => <li key={r.n}><Detail game={v.game} r={r} me={v.me.name} rival={rival} /></li>)}</ol> : v.played[0] && <Detail game={v.game} r={v.played[0]} me={v.me.name} rival={rival} />}
      </section>
    </>
  );
}
