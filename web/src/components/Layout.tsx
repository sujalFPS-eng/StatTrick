import { NavLink, Outlet, useNavigate } from "react-router-dom";
import PlayerSearch from "./PlayerSearch";
import { enc, url, useApi, type Meta } from "../lib/api";

const NAV = [
  ["/player", "Player"], ["/ballon-dor", "Ballon d'Or"], ["/studio", "Chart Studio"], ["/news", "News"], ["/replace", "Replace"], ["/screener", "Screener"], ["/compare", "Head-to-head"],
  ["/gaps", "Gaps"], ["/team", "Team"], ["/shortlist", "Shortlist"], ["/methodology", "Methodology"],
] as const;

export default function Layout() {
  const nav = useNavigate();
  const meta = useApi<Meta>(url("/meta"));
  return (
    <div className="shell">
      <header className="topbar">
        <NavLink to="/" className="brand">stattrick</NavLink>
        <nav className="nav" aria-label="Main">
          {NAV.map(([to, name]) => <NavLink key={to} to={to}>{name}</NavLink>)}
        </nav>
        <PlayerSearch className="search" onPick={(p) => nav(`/player/${enc(p)}`)} />
      </header>
      <main style={{ display: "flex", flexDirection: "column", gap: 22 }}>
        <Outlet />
      </main>
      <footer>
        Tactical data from <a href="https://fbref.com/">FBref</a>, xG and xA from <a href="https://understat.com/">Understat</a>,
        values from <a href="https://www.transfermarkt.com/">Transfermarkt</a>.
        {meta.data && <> {meta.data.players.toLocaleString("en-GB")} players · season {meta.data.current_season} · model built {meta.data.built_on ?? "weekly"}.</>}
      </footer>
    </div>
  );
}
