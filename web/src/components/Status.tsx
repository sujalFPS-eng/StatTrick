import type { ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { enc, url, useApi, type Meta, type SearchHit } from "../lib/api";
import PlayerSearch from "./PlayerSearch";

/** Grey blocks shaped like what is coming. First load only: on a refetch keep the old content inside <Busy>. */
export function Skeleton({ shape = "chart", height = 300, what = "Loading" }: { shape?: "chart" | "table" | "line" | "cards"; height?: number; what?: string }) {
  return (
    <div role="status" className={`skel-${shape}`}>
      <span className="sr-only">{what}…</span>
      {shape === "chart" ? <div className="skel" style={{ height }} />
        : shape === "line" ? <div className="skel" style={{ height: 22, maxWidth: 420 }} />
        : Array.from({ length: shape === "table" ? 8 : 3 }, (_, i) => <div key={i} className="skel" style={{ height: shape === "table" ? 32 : 160 }} />)}
    </div>
  );
}

/** Dims the last render while a new one loads. */
export const Busy = ({ on, children }: { on: boolean; children: ReactNode }) => <div className={`stack${on ? " busy" : ""}`} aria-busy={on}>{children}</div>;

export function Loading({ what = "Loading" }: { what?: string }) {
  return <section className="card"><Skeleton what={what} /></section>;
}

/** One sentence and the button that fixes it. */
export function EmptyState({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return <div className="state"><p>{children}</p>{action}</div>;
}

/** A failed request. A wrong name gets a search, anything else a retry. */
export function ErrorBox({ error, retry }: { error: string; retry?: () => void }) {
  const [, kind, name] = /^Unknown (player|club): (.+)$/.exec(error) ?? [];
  if (kind) return <Unknown kind={kind} name={name} />;
  return (
    <div className="notice" role="alert">
      {/fetch|network|load failed/i.test(error) ? "Couldn't reach the data server. It may" : `Couldn't load this: ${error.replace(/\.$/, "")}. The data server may`} be waking up; try again in a few seconds.
      {retry && <div style={{ marginTop: 10 }}><button type="button" className="btn-sm" onClick={retry}>Try again</button></div>}
    </div>
  );
}

const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
function Unknown({ kind, name }: { kind: string; name: string }) {
  const nav = useNavigate(), { pathname } = useLocation();
  const hits = useApi<SearchHit[]>(kind === "player" ? url("/players", { q: name, limit: 5 }) : null).data ?? [], clubs = useApi<Meta>(kind === "club" ? url("/meta") : null).data?.clubs ?? [];
  const same = hits.find((h) => plain(h.player) === plain(name)), start = plain(name).slice(0, 4), near = clubs.filter((c) => start.length > 2 && plain(c).split(" ").some((w) => w.startsWith(start)));
  // the same name in another spelling isn't a mistake worth a message
  if (same && same.player !== name && pathname.startsWith("/player/")) return <Navigate to={`/player/${enc(same.player)}${window.location.search}`} replace />;
  const at = (c: string) => (pathname.startsWith("/gaps") ? `/gaps?club=${enc(c)}` : `/team/${enc(c)}`);
  return (
    <section className="card" role="alert">
      <meta name="robots" content="noindex" />
      <h2>We don't have a {kind} called "{name}"</h2>
      <p className="muted" style={{ margin: 0 }}>{kind === "player" ? "StatTrick covers players from the top five leagues." : "StatTrick covers clubs from the top five leagues."}{hits.length || near.length ? " Did you mean one of these?" : " Check the spelling, or search."}</p>
      <div className="chips">
        {hits.map((h) => <Link key={h.player} className="chip toggle" to={`/player/${enc(h.player)}`}>{h.player}, {h.squad}</Link>)}
        {near.map((c) => <Link key={c} className="chip toggle" to={at(c)}>{c}</Link>)}
      </div>
      {kind === "player" ? <PlayerSearch className="find" placeholder="Search players" label="Search for the right player" onPick={(p) => nav(`/player/${enc(p)}`)} />
        : <label className="field find">Pick a club<select value="" onChange={(e) => nav(at(e.target.value))}><option value="" disabled>Choose</option>{clubs.map((c) => <option key={c}>{c}</option>)}</select></label>}
    </section>
  );
}
