import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { enc, url, useApi, type Meta } from "../lib/api";
import { monthYear, season } from "../lib/format";

const S = { fill: "none", stroke: "currentColor", strokeWidth: 3 };
/** One pitch line drawing per page, cropped at the right edge. */
const MOTIFS = {
  circle: <><circle cx="110" cy="100" r="70" {...S} /><circle cx="110" cy="100" r="4" fill="currentColor" /><path d="M110 0v200" {...S} /></>,
  corner: <><path d="M200 20A90 90 0 0 0 110 -70M200 110A180 180 0 0 1 20 -70" {...S} transform="translate(0 70)" /><path d="M20 0H200V200" {...S} /></>,
  goal: <><path d="M30 170V50H190V170" {...S} strokeWidth="5" /><path d="M62 50V170M94 50V170M126 50V170M158 50V170M30 80H190M30 110H190M30 140H190" {...S} strokeWidth="1.5" /></>,
  swap: <><path d="M30 75H170M140 45l30 30-30 30M180 135H40M70 105l-30 30 30 30" {...S} strokeWidth="5" /></>,
  halfway: <><path d="M110 0v200M0 100h200" {...S} /><circle cx="110" cy="100" r="55" {...S} /></>,
  box: <><path d="M200 20H70V180H200M200 62H150V138H200" {...S} /><path d="M70 72A40 40 0 0 0 70 128" {...S} /><circle cx="108" cy="100" r="4" fill="currentColor" /></>,
  star: <path d="M110 25l23 50 55 6-41 37 11 54-48-27-48 27 11-54-41-37 55-6z" {...S} strokeWidth="4" />,
};

interface Props {
  title: ReactNode; eyebrow?: ReactNode;
  /** The answer in one computed sentence. null while loading: draws a bar, never stale text. */
  finding?: ReactNode | null;
  tone?: "white" | "night" | "blue" | "orange" | "pitch" | "split";
  motif?: keyof typeof MOTIFS;
  /** Controls in the right column. */
  actions?: ReactNode;
  /** Full-width content under both columns: a podium, KPIs. */
  children?: ReactNode;
}
export default function PageHeader({ title, eyebrow, finding, tone = "white", motif, actions, children }: Props) {
  return (
    <section className={`page-head ${tone}`}>
      {motif && <div className="motif-box" aria-hidden="true"><svg className="motif" viewBox="0 0 200 200">{MOTIFS[motif]}</svg></div>}
      <div className="page-head-main">
        <div className="page-head-text">
          {eyebrow && <div className="eyebrow">{eyebrow}</div>}
          <h1>{title}</h1>
          {finding === null ? <div className="skel" role="status" aria-label="Loading" style={{ height: 24, width: "min(420px, 80%)" }} /> : finding !== undefined && <p className="finding">{finding}</p>}
        </div>
        {actions && <div className="page-head-actions">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

/** "Stats: up to 11 games in 2026-27 · Prices and contracts: June 2026" */
export function Freshness({ className = "chip fresh" }: { className?: string }) {
  const { data: m } = useApi<Meta>(url("/meta"));
  const bits = m ? [m.stats_rounds ? `Stats: up to ${m.stats_rounds} games in ${season(m.current_season)}` : `Stats: ${season(m.current_season)}`, m.values_as_of && `Prices and contracts: ${monthYear(m.values_as_of)}`].filter(Boolean) : [];
  return bits.length ? <span className={className}>{bits.join(" · ")}</span> : null;
}

/** Switches between sibling pages, carrying the club or the player along. */
export function SiblingTabs({ group, club, player }: { group: "scouting" | "clubs"; club?: string; player?: string }) {
  const here = window.location.pathname, p = player ? `?player=${enc(player)}` : "";
  const tabs = group === "clubs" ? [["/team", "Squad and prices", club ? `/team/${enc(club)}` : "/team"], ["/gaps", "What a club needs", club ? `/gaps?club=${enc(club)}` : "/gaps"]]
    : [["/screener", "Find bargains", "/screener"], ["/replace", "Find a replacement", `/replace${p}`], ["/compare", "Compare players", `/compare${p}`]];
  return (
    <nav className="seg" aria-label={group === "clubs" ? "Club pages" : "Scouting pages"}>
      {tabs.map(([base, name, to]) => <Link key={base} to={to} className={here.startsWith(base) ? "on" : ""} aria-current={here.startsWith(base) ? "page" : undefined}>{name}</Link>)}
    </nav>
  );
}
