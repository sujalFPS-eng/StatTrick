import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { enc, url, useApi, type Compare, type Meta, type PlayerDetail, type Row, type SearchHit } from "../../lib/api";
import { eur, monthYear, posName, season, short } from "../../lib/format";
import { useShortlist } from "../../lib/shortlist";
import ChartCard from "../ChartCard";
import { ErrorBox, Skeleton } from "../Status";
import { STAT_GROUP, statGroup, type ButterflyRow, type ChartProps, type PizzaSlice } from "../charts";
import type { ShareSpec } from "../share/types";

export const nOf = (r: Row, k: string) => (typeof r[k] === "number" ? (r[k] as number) : null);
export const sOf = (r: Row, k: string) => String(r[k] ?? "");
/** "Ipswich Town · priced at Göztepe": a price set before the player moved says so wherever it stands. A video has room for one of the two. */
export const clubOf = (r: Row, p?: ChartProps) => [!(p?.width && r.priced_at) && r.squad, r.priced_at && `priced at ${r.priced_at}`].filter(Boolean).join(" · ");
/** Bargain hooks lead with somebody still at the club they were priced at. */
export const settled = (rs: Row[]) => rs.filter((r) => !r.priced_at);
export const has = (...vs: unknown[]) => vs.every((v) => typeof v === "number");
export const ageOf = (v: unknown) => (typeof v === "number" ? Math.floor(v) : "—");
/** outside_band as a dot colour: blue under the fair range, orange over it. */
export const toneOf = (r: Row) => (r.outside_band === 1 ? "under" : r.outside_band === -1 ? "over" : "fair");
export const plural = (k: number, one: string, many = `${one}s`) => `${k} ${k === 1 ? one : many}`;
/** "Arsenal's", "Wolves'". */
export const poss = (s: string) => `${s}'${s.endsWith("s") ? "" : "s"}`;

export const PRICES = "Market prices: FotMob and Transfermarkt averaged, estimates by StatTrick", STATS = "FotMob, FBref and Understat stats";
/** How recent the numbers are, for captions and exports. */
export function useDates() {
  const m = useApi<Meta>(url("/meta")).data;
  return {
    values: m?.values_as_of ? `Values: ${monthYear(m.values_as_of)}` : undefined,
    forecast: m?.forecast_for ? monthYear(m.forecast_for) : "next June",
    month: m?.values_as_of ? monthYear(m.values_as_of) : "the last update",
    stats: m?.stats_rounds ? `Stats: up to ${m.stats_rounds} games in ${season(m.current_season)}` : undefined,
    career: m?.current_season ? "Last six seasons, recent ones count more" : undefined,
  };
}

type Card = Omit<Parameters<typeof ChartCard>[0], "share" | "children" | "source">;
interface PlotProps extends Card {
  /** Draws the chart; the export calls it again with a size. */
  draw: (p: ChartProps) => ReactNode;
  hook: string; from: string; asOf?: string; path?: string;
  /** Nothing here should end up in a video: thin or undated data. */
  noShare?: boolean;
  /** Extra small print after the source and date. */
  note?: ReactNode;
}
/** A chart card whose video version is the same drawing. */
export function PlotCard({ draw, hook, from, asOf, path, note, noShare, ...card }: PlotProps) {
  const share: ShareSpec | undefined = noShare ? undefined : { hook, source: from, asOf, path: path && `${path}${card.id && !path.includes("#") ? `#${card.id}` : ""}`, render: draw };
  return <ChartCard {...card} share={share} source={<>{note && <>{note}<br /></>}{[from, asOf].filter(Boolean).join(" · ")}</>}>{draw({})}</ChartCard>;
}

/** Both players' percentiles, one row per stat recorded for at least one of them. */
export function flyRows(d: Compare, a: string, b: string): ButterflyRow[] {
  const pa = d.percentiles_all[a] ?? {}, pb = d.percentiles_all[b] ?? {}, row = (p: string) => d.players.find((x) => x.player === p) ?? {};
  return Object.keys(STAT_GROUP).filter((s) => pa[s] != null || pb[s] != null)
    .map((s) => ({ key: s, label: short(s), group: statGroup(s, d.basis_position), l: pa[s] ?? null, r: pb[s] ?? null, lv: nOf(row(a), s), rv: nOf(row(b), s) }));
}
/** Fewer shared stats than this say nothing about who is better. */
export const ENOUGH = 4;
/** How many stats each side leads, out of those recorded for both. */
export function score(rows: ButterflyRow[]) {
  const both = rows.filter((r) => r.l !== null && r.r !== null);
  return { left: both.filter((r) => r.l! > r.r!).length, right: both.filter((r) => r.r! > r.l!).length, of: both.length };
}

export const GK_STATS = ["saves_per90", "psxg_net_per90", "clr_per90", "pass_per90", "long_per90"];
export const pizzaSlices = (d: PlayerDetail): PizzaSlice[] => {
  const pos = d.profile.pos_clean, gk = pos === "GK";
  return d.stats.filter((s) => (gk ? GK_STATS.includes(s.stat) : STAT_GROUP[s.stat] && STAT_GROUP[s.stat] !== "Shot-stopping"))
    .map((s) => ({ stat: s.stat, label: short(s.stat), group: statGroup(s.stat, pos), pct: s.percentile, value: s.value }));
};
/** What can be called a weak spot: the stats the position is about, below the middle, and not
 *  explained by the team. A centre-back who rarely has to tackle isn't weak at it. */
export const weakSpots = (d: PlayerDetail) => new Set(d.stats.filter((s) => s.key !== false && !s.team && (s.percentile ?? 99) < 50 && !(d.profile.pos_clean === "CB" && s.stat === "tkl_per90")).map((s) => s.stat));

export function SaveButton({ player, className = "btn-sm" }: { player: string; className?: string }) {
  const sl = useShortlist(), on = sl.has(player);
  return <button type="button" className={className} aria-pressed={on} onClick={() => (on ? sl.remove([player]) : sl.add([player]))}>{on ? "★ Saved" : "☆ Shortlist"}</button>;
}

/** One candidate: name, club, the number that matters, price against model. */
export function PlayerTile({ r, stat, action }: { r: Row; stat?: { label: string; value: string }; action?: ReactNode }) {
  const name = sOf(r, "player"), up = (nOf(r, "predicted_value_m") ?? 0) >= (nOf(r, "actual_value_m") ?? 0);
  return (
    <article className="p-tile">
      <div className="small muted">{clubOf(r)}</div>
      <h3><Link to={`/player/${enc(name)}`}>{name}</Link></h3>
      <div className="small muted">{posName(r.pos_clean)}, {ageOf(r.age_clean)}</div>
      {stat && <div className="p-stat"><b>{stat.value}</b> {stat.label}</div>}
      <div className="p-price" title="Market price, then our estimate"><span>{eur(r.actual_value_m)}</span><span aria-label="our estimate" className={up ? "pos" : "neg"}>→ {eur(r.predicted_value_m)}</span></div>
      {action ?? <SaveButton player={name} />}
    </article>
  );
}

/** The most expensive active players as cards, for pages that start with picking somebody. */
export function PlayerStart({ title, limit = 6, onPick }: { title: string; limit?: number; onPick: (p: string) => void }) {
  const res = useApi<SearchHit[]>(url("/players", { limit, active_only: true }));
  if (res.error) return <ErrorBox error={res.error} retry={res.retry} />;
  if (!res.data) return <Skeleton shape="cards" />;
  return (
    <>
      <h2>{title}</h2>
      <div className="start-cards">{res.data.map((h) => <button key={h.player} type="button" className="start-card" onClick={() => onPick(h.player)}><span className="small muted">{h.squad}</span><strong>{h.player}</strong><span className="muted">{posName(h.pos_clean)}, {ageOf(h.age_clean)} · {eur(h.actual_value_m)}</span></button>)}</div>
    </>
  );
}

/** A chart height for wide screens, where it sits beside a taller card; phones and exports keep the chart's own. */
export const tall = (p: ChartProps, h: number) => ({ height: p.height ?? (p.width || window.innerWidth < 1000 ? undefined : h) });

/** Numbers inside a page header. */
export function HeadStats({ items }: { items: { label: string; value: ReactNode; note?: ReactNode }[] }) {
  return <dl className="head-stats">{items.map((i) => <div key={i.label}><dt>{i.label}</dt><dd>{i.value}</dd>{i.note && <dd className="note">{i.note}</dd>}</div>)}</dl>;
}

/** How to read anything scored against the same position. */
export const READ = "Every number is a score out of 100: how many of 100 players in the same position this player beats. 50 is the middle, 90 and up is among the best. Recent seasons count more.";

/** Stats as they read in a sentence. */
export const NOUN: Record<string, string> = {
  gls_per90: "goals", ast_per90: "assists", xg_per90: "expected goals", xag_per90: "expected assists", sh_per90: "shots", sot_per90: "shots on target", prgc_per90: "forward runs", prgp_per90: "forward passes", pass_per90: "passes completed", long_per90: "long passes", final3_per90: "passes into the final third", box_per90: "touches in the box", drb_per90: "dribbles", rec_per90: "balls won back", press_per90: "balls won high up",
  tkl_per90: "tackles", int_per90: "interceptions", clr_per90: "clearances", blk_per90: "shots blocked", aer_won_per90: "headers won", saves_per90: "saves", psxg_net_per90: "goals prevented",
};

const CLUB = "stattrick.club";
/** The club last looked at, shared by Team and Gaps. */
export const lastClub = () => { try { return localStorage.getItem(CLUB) || "Arsenal"; } catch { return "Arsenal"; } };
export const rememberClub = (c: string) => { try { localStorage.setItem(CLUB, c); } catch { /* private mode */ } };
