import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, useNavigationType } from "react-router-dom";
import PlayerSearch from "./PlayerSearch";
import { Freshness } from "./PageHeader";
import ShareProvider from "./share/ShareProvider";
import { enc, url, useApi, type Meta } from "../lib/api";
import { monthYear } from "../lib/format";
import { useShortlist } from "../lib/shortlist";

type Item = readonly [to: string, name: string];
const MAIN: Item[] = [["/player", "Player"], ["/play", "Play"], ["/ballon-dor", "Ballon d'Or"], ["/studio", "Chart Studio"], ["/stories", "Stories"], ["/news", "News"]];
const GROUPS: { name: string; items: Item[] }[] = [
  { name: "Find players", items: [["/screener", "Find bargains"], ["/replace", "Find a replacement"], ["/compare", "Compare players"]] },
  { name: "Clubs", items: [["/team", "Squad and prices"], ["/gaps", "What a club needs"]] },
];

/** Opens on click; arrow keys move, Esc closes and returns to the button. */
function Group({ name, items }: { name: string; items: Item[] }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  const links = () => [...(box.current?.querySelectorAll<HTMLElement>(".menu a") ?? [])];
  return (
    <div className="nav-group" ref={box} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}
         onKeyDown={(e) => {
           if (e.key === "Escape" && open) { setOpen(false); box.current?.querySelector("button")?.focus(); }
           if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
           e.preventDefault();
           if (!open) { setOpen(true); requestAnimationFrame(() => links()[0]?.focus()); return; }
           const l = links(), i = l.indexOf(document.activeElement as HTMLElement), n = l.length;
           l[(i + (e.key === "ArrowDown" ? 1 : i < 0 ? 0 : -1) + n) % n]?.focus();
         }}>
      <button type="button" aria-expanded={open} className={items.some(([to]) => pathname.startsWith(to)) ? "active" : ""} onClick={() => setOpen(!open)}>{name} <span aria-hidden="true">▾</span></button>
      {open && <div className="menu">{items.map(([to, n]) => <NavLink key={to} to={to}>{n}</NavLink>)}</div>}
    </div>
  );
}

function PhoneMenu({ close }: { close: () => void }) {
  const panel = useRef<HTMLElement>(null);
  useEffect(() => { panel.current?.querySelector("a")?.focus(); }, []);
  return (
    <nav id="phone-menu" className="phone-menu" aria-label="Main" ref={panel} onKeyDown={(e) => e.key === "Escape" && close()}>
      {[{ name: "", items: MAIN }, ...GROUPS, { name: "More", items: [["/shortlist", "Shortlist"], ["/methodology", "How it works"]] as Item[] }].map((g) => (
        <div key={g.name}>
          {g.name && <div className="eyebrow">{g.name}</div>}
          {g.items.map(([to, n]) => <NavLink key={to} to={to} onClick={close}>{n}</NavLink>)}
        </div>
      ))}
    </nav>
  );
}

export default function Layout() {
  const nav = useNavigate();
  const meta = useApi<Meta>(url("/meta"));
  const saved = useShortlist().list.length;
  const [menu, setMenu] = useState(false);
  const menuBtn = useRef<HTMLButtonElement>(null);
  const { pathname, hash } = useLocation(), how = useNavigationType();
  useEffect(() => { setMenu(false); if (how !== "POP" && !hash) window.scrollTo(0, 0); }, [pathname]);     // eslint-disable-line react-hooks/exhaustive-deps -- a new page starts at its top; Back keeps its place
  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/" className="brand"><img src="/favicon.svg" alt="" width="32" height="32" />stattrick</Link>
        <nav className="nav" aria-label="Main">
          {MAIN.map(([to, name]) => <NavLink key={to} to={to}>{name}</NavLink>)}
          {GROUPS.map((g) => <Group key={g.name} {...g} />)}
        </nav>
        <PlayerSearch className="search" onPick={(p) => nav(`/player/${enc(p)}`)} />
        <NavLink to="/shortlist" className="saved" aria-label={`Shortlist, ${saved} saved`}><span aria-hidden="true">☆</span><span className="wide">Shortlist</span>{saved > 0 && <b>{saved}</b>}</NavLink>
        <button type="button" className="menu-btn" ref={menuBtn} aria-expanded={menu} aria-controls="phone-menu" onClick={() => setMenu(!menu)}>{menu ? "Close" : "Menu"}</button>
        {menu && <PhoneMenu close={() => { setMenu(false); menuBtn.current?.focus(); }} />}
      </header>
      <main>
        <ShareProvider><Outlet /></ShareProvider>
      </main>
      <footer>
        <Freshness /> <Link to="/methodology">How it works</Link> · <Link to="/methodology#words">Every word explained</Link><br />
        This season's stats from <a href="https://www.fotmob.com/">FotMob</a>, earlier seasons from <a href="https://fbref.com/">FBref</a> and <a href="https://understat.com/">Understat</a>,
        market prices from <a href="https://www.fotmob.com/">FotMob</a>.
        {meta.data && <> {meta.data.players.toLocaleString("en-GB")} players{meta.data.built_on && <>, estimates last updated in {monthYear(meta.data.built_on)}</>}.</>}
      </footer>
    </div>
  );
}
