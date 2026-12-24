import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { enc, url, useApi, type NewsFeed, type NewsItem, type Roundup } from "../lib/api";
import { HeadlineBars, surname } from "../components/charts";
import PageHeader from "../components/PageHeader";
import { PlotCard, plural } from "../components/pages/bits";
import { Busy, EmptyState, Skeleton } from "../components/Status";

export function ago(iso: string | null): string {
  if (!iso) return "";
  const mins = Math.round((Date.now() - Date.parse(iso)) / 60000);
  if (!Number.isFinite(mins)) return "";
  if (mins < 60) return `${Math.max(1, mins)} min ago`;
  if (mins < 48 * 60) return `${Math.round(mins / 60)} h ago`;
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

/** Google News often repeats the headline as the summary. */
const adds = (it: NewsItem) => !!it.summary && !it.summary.startsWith(it.title.slice(0, 50));

export function NewsRow({ it, showPlayers = true }: { it: NewsItem; showPlayers?: boolean }) {
  return (
    <article className="news-item">
      <div className="news-meta">
        <span className="news-source">{it.source}</span>
        {it.published && <time dateTime={it.published}>{ago(it.published)}</time>}
      </div>
      <h3><a href={it.link} target="_blank" rel="noopener noreferrer">{it.title}</a></h3>
      {adds(it) && <div className="small muted">{it.summary}</div>}
      {showPlayers && it.players && it.players.length > 0 && (
        <div className="chips">
          {it.players.map((p) => <Link key={p} className="chip" to={`/player/${enc(p)}`}>{p}</Link>)}
        </div>
      )}
    </article>
  );
}

const DAY = 864e5;
/** Today, Yesterday or Earlier on the reader's own clock; just after midnight, last evening still counts as today. */
function dayOf(iso: string | null): string {
  if (!iso || !Number.isFinite(Date.parse(iso))) return "Earlier";
  const mid = new Date().setHours(0, 0, 0, 0), t = Date.parse(iso);
  return t >= mid || Date.now() - t < DAY / 2 ? "Today" : t >= mid - DAY ? "Yesterday" : "Earlier";
}

export default function News() {
  const nav = useNavigate();
  const [all, setAll] = useState(false), [source, setSource] = useState(""), [who, setWho] = useState("");
  const feed = useApi<NewsFeed>(url("/news", { transfers_only: !all, limit: 60 })), roundup = useApi<Roundup>(url("/news/roundup")).data;
  const every = feed.data?.items ?? [], items = every.filter((i) => (!source || i.source === source) && (!who || i.players?.includes(who)));
  const tally = (xs: string[]) => [...xs.reduce((m, x) => m.set(x, (m.get(x) ?? 0) + 1), new Map<string, number>())].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const talk = tally(every.flatMap((i) => [...new Set(i.players ?? [])])).slice(0, 8), outlets = tally(every.map((i) => i.source));
  const [lead, ...rest] = items, days = ["Today", "Yesterday", "Earlier"].map((d) => [d, rest.filter((i) => dayOf(i.published) === d)] as const).filter(([, l]) => l.length);
  const kind = all ? "football" : "transfer", down = !!feed.error || (!!feed.data && !every.length), top = talk[0] && talk[0][1] > 1 ? talk[0] : null;

  return (
    <>
      <PageHeader title="News" eyebrow="Football headlines from trusted outlets, with links to the players" motif="corner"
        finding={down ? "Headlines aren't loading right now." : !feed.data ? null : `${plural(every.length, `${kind} story`, `${kind} stories`)} from ${plural(outlets.length, "outlet")}.${top ? ` Most mentioned: ${top[0]}, ${top[1]} times.` : ""}`}
        actions={<div className="seg" role="group" aria-label="Stories">{[false, true].map((v) => <button key={String(v)} type="button" className={all === v ? "on" : ""} aria-pressed={all === v} onClick={() => { setAll(v); setSource(""); setWho(""); }}>{v ? "All football" : "Transfers"}</button>)}</div>} />

      {roundup && roundup.sentences.length > 0 && (
        <section className="card night roundup">
          <h2>Today's transfer roundup</h2>
          <div>{roundup.sentences.map((s, i) => (
            <p key={i}>{s.text}{s.cites.map((n) => <a key={n} className="cite" href={roundup.sources.find((x) => x.n === n)?.link} target="_blank" rel="noopener noreferrer" aria-label={`Source ${n}`}>[{n}]</a>)}</p>
          ))}</div>
          <ol className="roundup-sources">{roundup.sources.map((s) => <li key={s.n} value={s.n}><a href={s.link} target="_blank" rel="noopener noreferrer">{s.title}</a> · {s.source}</li>)}</ol>
          <p className="small muted" style={{ margin: 0 }}>Written by AI from the headlines linked above. A rumour is still a rumour, so open the source before you believe it.</p>
        </section>
      )}

      {!feed.data && !feed.error && <Skeleton shape="table" what="Fetching headlines" />}
      {down && (
        <EmptyState action={<div className="chips" style={{ justifyContent: "center" }}><button type="button" className="btn" onClick={feed.retry}>Try again</button><Link className="btn ghost" to="/ballon-dor">Ballon d'Or race</Link><Link className="btn ghost" to="/screener">Find bargains</Link></div>}>
          The news feeds didn't answer. They refresh every 30 minutes.
        </EmptyState>
      )}
      {!down && feed.data && (
        <Busy on={feed.loading}>
          <div className="news-cols">
            <section className="card">
              {(who || source) && <div className="chips">{who && <button type="button" className="chip removable slim" onClick={() => setWho("")}>{who} <span aria-hidden="true">✕</span></button>}{source && <button type="button" className="chip removable slim" onClick={() => setSource("")}>{source} <span aria-hidden="true">✕</span></button>}{who && <button type="button" className="chip toggle" onClick={() => nav(`/player/${enc(who)}`)}>Open {surname(who)}'s page</button>}</div>}
              {!lead ? <EmptyState action={<button type="button" className="btn" onClick={() => { setWho(""); setSource(""); }}>Show every story</button>}>No stories match both choices.</EmptyState> : <>
                <article className="lead-story stack" style={{ gap: 12 }}>
                  <div className="news-meta"><span className="news-source">{lead.source}</span>{lead.published && <time dateTime={lead.published}>{ago(lead.published)}</time>}</div>
                  <h2><a href={lead.link} target="_blank" rel="noopener noreferrer">{lead.title}</a></h2>
                  {adds(lead) && <p>{lead.summary}</p>}
                  {!!lead.players?.length && <div className="chips">{lead.players.map((p) => <Link key={p} className="chip" to={`/player/${enc(p)}`}>{p}</Link>)}</div>}
                </article>
                {days.map(([d, l]) => <div key={d}><h3 className="news-day">{d}</h3><div className="news-list">{l.map((it) => <NewsRow key={it.link} it={it} />)}</div></div>)}
              </>}
            </section>
            <aside className="news-side">
              {(talk[2]?.[1] ?? 0) >= 2 && <PlotCard title="Most mentioned" question="Stories that name each player. Pick one to filter the list." hook={`${talk[0][0]} is the most mentioned player in today's ${kind} news`} from={`${plural(every.length, "headline")} from ${plural(outlets.length, "outlet")}`} asOf={new Date().toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })} path="/news"
                draw={(p) => <HeadlineBars rows={talk.map(([name, value]) => ({ name, value }))} valueLabel="Stories" highlight={who ? [who] : undefined} onPick={(n) => setWho(who === n ? "" : n)} {...p} />} />}
              {outlets.length > 1 && <section className="card"><h2>Outlets</h2><div className="chips" role="group" aria-label="Outlet">{outlets.map(([s, n]) => <button key={s} type="button" className={`chip toggle ${source === s ? "on" : ""}`} aria-pressed={source === s} onClick={() => setSource(source === s ? "" : s)}>{s} {n}</button>)}</div></section>}
            </aside>
          </div>
        </Busy>
      )}
    </>
  );
}

/** Player page card: Google News search for the player's name. */
export function PlayerNews({ player }: { player: string }) {
  const res = useApi<{ items: NewsItem[] }>(url(`/players/${enc(player)}/news`, { limit: 6 }));
  return (
    <section className="card">
      <h2>In the news</h2>
      {res.loading && !res.data && <Skeleton shape="line" what="Fetching headlines" />}
      {res.error && <p className="small muted">News isn't available right now.</p>}
      {res.data && !res.data.items.length && <p className="small muted">No recent headlines found for {player}.</p>}
      {res.data && res.data.items.length > 0 && (
        <div className="news-list">{res.data.items.map((it) => <NewsRow key={it.link} it={it} showPlayers={false} />)}</div>
      )}
    </section>
  );
}
