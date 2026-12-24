import { Link } from "react-router-dom";
import type { Games } from "../lib/useGames";
import AccountDialog from "./AccountDialog";

/** The line under a game's title: the way back to all games, who is playing, and anything wrong with saving. */
export default function PlayerBar({ g, home = false, invited = false }: { g: Games; /** On the page of all games. */ home?: boolean; invited?: boolean }) {
  return (
    <>
      <div className="curl-who">
        {!home && <Link to="/play">← All games</Link>}
        <span>{g.account ? <>Playing as <b>{g.account.name}</b></> : "Playing as a guest"}</span>
        {g.account ? <button type="button" className="link-btn" onClick={g.leave}>Log out</button> : <button type="button" className="link-btn" onClick={() => g.setLogin(true)}>Log in or sign up</button>}
      </div>
      {g.notice && <div className="notice" role="alert">{g.notice}</div>}
      {g.trouble && <div className="notice" role="status">Your last results are on this device but not in your account yet. We'll keep trying.</div>}
      {!g.kept && <div className="notice" role="alert">Your browser isn't saving progress, so your points won't be kept.</div>}
      {g.login && <AccountDialog invited={invited} onClose={() => g.setLogin(false)} onDone={(a) => { g.setNotice(""); g.setAccount(a); g.setLogin(false); }} />}
    </>
  );
}
