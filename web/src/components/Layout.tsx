import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, useNavigationType } from "react-router-dom";
import PageGuard from "./PageGuard";
import PlayerSearch from "./PlayerSearch";
import { Freshness } from "./PageHeader";
import ShareProvider from "./share/ShareProvider";
import { enc, url, useApi, type Meta } from "../lib/api";
import { monthYear } from "../lib/format";
import { GROUPS, isAt, MAIN, MAKER, MORE, pageInfo, type PageInfo, type Place } from "../lib/nav";
import { useShortlist } from "../lib/shortlist";

const SITE = import.meta.env.VITE_SITE_URL as string;

/** Opens on click; arrow keys move, Esc closes and returns to the button. */
function Group({ name, items }: { name: string; items: Place[] }) {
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
      <button type="button" aria-expanded={open} className={items.some((p) => isAt(pathname, p.to)) ? "active" : ""} onClick={() => setOpen(!open)}>{name} <span aria-hidden="true">▾</span></button>
      {open && <div className="menu">{items.map((p) => <NavLink key={p.to} to={p.to}><b>{p.name}</b><small>{p.ask}</small></NavLink>)}</div>}
    </div>
  );
}

function PhoneMenu({ close }: { close: () => void }) {
  const panel = useRef<HTMLElement>(null);
  useEffect(() => { panel.current?.querySelector("a")?.focus(); }, []);
  return (
    <nav id="phone-menu" className="phone-menu" aria-label="Main" ref={panel} onKeyDown={(e) => e.key === "Escape" && close()}>
      {[...GROUPS, { name: "This season", items: MAIN }, { name: "More", items: [{ to: "/", name: "Home", ask: "" }, ...MORE] }].map((g) => (
        <div key={g.name}>
          <div className="eyebrow">{g.name}</div>
          {g.items.map((p) => <NavLink key={p.to} to={p.to} end={p.to === "/"} onClick={close}><b>{p.name}</b>{p.ask && <small>{p.ask}</small>}</NavLink>)}
        </div>
      ))}
    </nav>
  );
}

/** Keeps the tab title and what search engines read in step with the page on screen. */
function describe({ path, title, about }: PageInfo) {
  document.title = title;
  document.querySelector('meta[name="description"]')?.setAttribute("content", about);
  if (!SITE) return;                       // no address yet: see web/seo.ts
  let link = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!link) { link = document.createElement("link"); link.rel = "canonical"; document.head.append(link); }
  link.href = SITE + path;
}

export default function Layout() {
  const nav = useNavigate();
  const meta = useApi<Meta>(url("/meta"));
  const saved = useShortlist().list.length;
  const [menu, setMenu] = useState(false);
  const menuBtn = useRef<HTMLButtonElement>(null);
  const { pathname, hash } = useLocation(), how = useNavigationType();
  useEffect(() => { setMenu(false); if (how !== "POP" && !hash) window.scrollTo(0, 0); }, [pathname]);     // eslint-disable-line react-hooks/exhaustive-deps -- a new page starts at its top; Back keeps its place
  const page = pageInfo(pathname);
  useEffect(() => describe(page), [pathname]);     // eslint-disable-line react-hooks/exhaustive-deps -- page comes from pathname
  return (
    <div className="shell">
      {page.hidden && <meta name="robots" content="noindex" />}
      <header className="topbar">
        <Link to="/" className="brand" aria-label="StatTrick home"><img src="/favicon.svg" alt="" width="32" height="32" />stattrick</Link>
        <nav className="nav" aria-label="Main">
          {GROUPS.map((g) => <Group key={g.name} {...g} />)}
          {MAIN.map((p) => <NavLink key={p.to} to={p.to}>{p.name}</NavLink>)}
        </nav>
        {pathname !== "/" && <PlayerSearch placeholder="Search a player or club" label="Search players and clubs" onPick={(p) => nav(`/player/${enc(p)}`)} onClub={(c) => nav(`/team/${enc(c)}`)} />}
        <NavLink to="/shortlist" className="saved" aria-label={`Shortlist, ${saved} saved`}><span aria-hidden="true">☆</span><span className="wide">Shortlist</span>{saved > 0 && <b>{saved}</b>}</NavLink>
        <button type="button" className="menu-btn" ref={menuBtn} aria-expanded={menu} aria-controls="phone-menu" onClick={() => setMenu(!menu)}>{menu ? "Close" : "Menu"}</button>
        {menu && <PhoneMenu close={() => { setMenu(false); menuBtn.current?.focus(); }} />}
      </header>
      <main>
        <PageGuard at={pathname}><ShareProvider><Outlet /></ShareProvider></PageGuard>
      </main>
      <footer>
        <Freshness /> <Link to="/methodology">How it works</Link> · <Link to="/methodology#words">Every word explained</Link> · <Link to="/privacy">Privacy and terms</Link> · <Link to="/about">Built by {MAKER}</Link><br />
        Stats from <a href="https://www.fotmob.com/">FotMob</a>, 2021-22 to 2024-25 mostly from <a href="https://fbref.com/">FBref</a> and <a href="https://understat.com/">Understat</a>,
        market prices averaged from <a href="https://www.fotmob.com/">FotMob</a> and <a href="https://www.transfermarkt.com/">Transfermarkt</a> (<a href="https://huggingface.co/datasets/minmaxxxer/transfermarkt-player-market-values-2026-11">copy of November 2026</a>, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>).
        {meta.data && <> {meta.data.players.toLocaleString("en-GB")} players{meta.data.built_on && <>, estimates last updated in {monthYear(meta.data.built_on)}</>}.</>}
      </footer>
    </div>
  );
}
