import { useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { points as curlerPoints, EMPTY } from "../lib/curler";
import { NO_PLAYS, ORDER, playKey, points } from "../lib/games";
import { GAMES, type GameKey } from "../lib/nav";
import { useGames, useToday } from "../lib/useGames";
import Friends from "../components/Friends";
import PageHeader from "../components/PageHeader";
import PlayerBar from "../components/PlayerBar";

const TONE: Record<GameKey, string> = { curler: "pitch", duel: "blue", four: "orange", sheet: "night" };
/** One drawing per game, so they can be told apart without reading. */
const PIC: Record<GameKey, React.ReactNode> = {
  curler: <path d="M6 44C22 42 24 14 38 16S50 34 74 8" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" />,
  duel: <><path d="M22 46V12M10 24 22 10l12 14" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" /><path d="M58 8v34M46 30l12 14 12-14" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" opacity=".5" /></>,
  four: <>{[0, 1, 2, 3].map((y) => [0, 1, 2, 3].map((x) => <rect key={`${x}${y}`} x={6 + x * 18} y={3 + y * 13} width="14" height="9" rx="3" fill="currentColor" opacity={[1, 0.65, 0.4, 0.2][y]} />))}</>,
  sheet: <>{[0, 1, 2].map((y) => [0, 1, 2].map((x) => <rect key={`${x}${y}`} x={16 + x * 17} y={3 + y * 17} width="14" height="14" rx="3" fill={(x + y) % 2 ? "none" : "currentColor"} stroke="currentColor" strokeWidth="2" />))}</>,
};

/** All games on one page: what's left today, then how friends are doing. */
export default function Play() {
  const [sp, setSp] = useSearchParams(), date = sp.get("date"), g = useGames(), today = useToday(), [invite, setInvite] = useState(() => sp.get("friend"));
  if (date) return <Navigate to={`${GAMES.curler.to}?date=${encodeURIComponent(date)}`} replace />;           // links from before there were other games
  const done = g.done(today), first = ORDER.find((k) => !done.has(k));
  const score = (k: GameKey) => (k === "curler" ? curlerPoints(g.save.results[today].marks) : points(k, g.plays.results[playKey(k, today)].marks));
  const begun = (k: GameKey) => (k === "curler" ? !!g.save.games[today]?.turns.length : !!g.plays.open[playKey(k, today)]);
  const sum = [...done].reduce((a, k) => a + score(k), 0);
  return (
    <>
      <PageHeader title="Play" eyebrow="Daily games" tone="white" motif="corner" finding={first ? "Four quick football games. New ones every day at midnight." : "All of today's games are done. New ones come at midnight."}
                  actions={<div className="curl-run"><div><b>{done.size}<small>/{ORDER.length}</small></b><span>played today</span></div><div><b>{sum}</b><span>points today</span></div><div><b>{g.points.toLocaleString("en-GB")}</b><span>all points</span></div></div>} />
      <PlayerBar g={g} home invited={!!invite} />
      <div className="games">
        {ORDER.map((k) => (
          <Link key={k} to={GAMES[k].to} className={`game ${TONE[k]}`}>
            <svg viewBox="0 0 80 56" aria-hidden="true">{PIC[k]}</svg>
            <strong>{GAMES[k].name}</strong>
            <span className="game-ask">{GAMES[k].ask}</span>
            <span className="game-go">{done.has(k) ? <><b>✓ {score(k)} points</b> See your result</> : begun(k) ? "Carry on →" : "Play →"}</span>
          </Link>
        ))}
      </div>
      <Friends key={g.account?.name ?? ""} account={g.account} today={today} synced={g.synced} invite={invite} onInviteDone={() => { setInvite(null); setSp({}, { replace: true }); }} onLogin={() => g.setLogin(true)} onAccount={g.setAccount}
               onExpired={() => { g.setAccount(null); g.setNotice("You've been logged out. Log in again to see your friends. Your points are safe."); }}
               onDeleted={() => { g.setAccount(null); g.keep(() => EMPTY); g.keepPlays(() => NO_PLAYS); g.setNotice("Your account is deleted."); }} />
    </>
  );
}
