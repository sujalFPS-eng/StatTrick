import { useState } from "react";
import { Link } from "react-router-dom";
import { enc, url, useApi, type NewsFeed, type NewsItem, type Roundup } from "../lib/api";
import { ErrorBox, Loading } from "../components/Status";

export function ago(iso: string | null): string {
  if (!iso) return "";
  const mins = Math.round((Date.now() - Date.parse(iso)) / 60000);
  if (!Number.isFinite(mins)) return "";
  if (mins < 60) return `${Math.max(1, mins)} min ago`;
  if (mins < 48 * 60) return `${Math.round(mins / 60)} h ago`;
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

export function NewsRow({ it, showPlayers = true }: { it: NewsItem; showPlayers?: boolean }) {
  return (
    <article className="news-item">
      <div className="news-meta">
        <span className="news-source">{it.source}</span>
        {it.published && <time dateTime={it.published}>{ago(it.published)}</time>}
      </div>
      <h3><a href={it.link} target="_blank" rel="noopener noreferrer">{it.title}</a></h3>
      {it.summary && it.summary !== it.title && <div className="small muted">{it.summary}</div>}
      {showPlayers && it.players && it.players.length > 0 && (
        <div className="chips">
          {it.players.map((p) => <Link key={p} className="chip" to={`/player/${enc(p)}`}>{p}</Link>)}
        </div>
      )}
    </article>
  );
}

export default function News() {
  const [all, setAll] = useState(false);
  const [source, setSource] = useState("");
  const feed = useApi<NewsFeed>(url("/news", { transfers_only: !all, limit: 60 }));
  const roundup = useApi<Roundup>(url("/news/roundup"));
  const items = (feed.data?.items ?? []).filter((i) => !source || i.source === source);

  return (
    <>
      <div className="page-title">
        <div>
          <h1>News</h1>
          <p>Transfer and player headlines from established outlets. Every item links to the original article.</p>
        </div>
      </div>

      {roundup.data && roundup.data.sentences.length > 0 && (
        <section className="card night roundup">
          <h2>Today's transfer roundup</h2>
          <div>
            {roundup.data.sentences.map((s, i) => (
              <p key={i}>{s.text}{s.cites.map((n) => (
                <a key={n} className="cite" href={roundup.data!.sources.find((x) => x.n === n)?.link} target="_blank" rel="noopener noreferrer"
                   aria-label={`Source ${n}`}>[{n}]</a>
              ))}</p>
            ))}
          </div>
          <ol className="roundup-sources">
            {roundup.data.sources.map((s) => (
              <li key={s.n} value={s.n}><a href={s.link} target="_blank" rel="noopener noreferrer">{s.title}</a> · {s.source}</li>
            ))}
          </ol>
          <p className="small muted" style={{ margin: 0 }}>Summarised by AI from the linked headlines only. Rumours are reported as rumours; check the source before relying on it.</p>
        </section>
      )}

      <section className="card">
        <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "end", justifyContent: "space-between" }}>
          <h2>{all ? "All football headlines" : "Transfer headlines"}</h2>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "end" }}>
            <label className="check"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />Show all football news</label>
            {feed.data && feed.data.sources.length > 1 && (
              <label className="field">Outlet
                <select value={source} onChange={(e) => setSource(e.target.value)}>
                  <option value="">All outlets</option>
                  {feed.data.sources.map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
            )}
          </div>
        </div>
        {feed.loading && <Loading what="Fetching headlines" />}
        {feed.error && <ErrorBox error={feed.error} />}
        {feed.data && !items.length && <div className="state">No headlines right now. Feeds refresh every 30 minutes.</div>}
        <div className="news-list">{items.map((it) => <NewsRow key={it.link} it={it} />)}</div>
      </section>
    </>
  );
}

/** Player page card: Google News search for the player's name. */
export function PlayerNews({ player }: { player: string }) {
  const res = useApi<{ items: NewsItem[] }>(url(`/players/${enc(player)}/news`, { limit: 6 }));
  return (
    <section className="card">
      <h2>In the news</h2>
      {res.loading && <Loading what="Fetching headlines" />}
      {res.error && <p className="small muted">News isn't available right now.</p>}
      {res.data && !res.data.items.length && <p className="small muted">No recent headlines found for {player}.</p>}
      {res.data && res.data.items.length > 0 && (
        <div className="news-list">{res.data.items.map((it) => <NewsRow key={it.link} it={it} showPlayers={false} />)}</div>
      )}
    </section>
  );
}
