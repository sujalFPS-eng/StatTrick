import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { enc, url, useApi, type Stories } from "../lib/api";
import { GROUPS, PLACES, type Place } from "../lib/nav";
import { recentPlayers } from "../lib/recent";
import { surname } from "../components/charts";
import PlayerSearch from "../components/PlayerSearch";

const EXAMPLES = ["Lamine Yamal", "Erling Haaland", "Jude Bellingham"];
const TOOLS: { name: string; items: Place[] }[] = [...GROUPS, { name: "Charts and news", items: [PLACES.studio, PLACES.stories, PLACES.news] }];

/** The front door: one search, what is live today, and every tool by the question it answers. */
export default function Home() {
  const nav = useNavigate(), recent = recentPlayers();
  const story = useApi<Stories>(url("/stories")), race = useApi<{ rows: { player_name: string; stattrick_player: string | null; team_title: string }[] }>(url("/ballon-dor", { limit: 3 }));
  const first = race.data?.rows[0], next = race.data?.rows.slice(1).map((r) => surname(r.stattrick_player ?? r.player_name)), top = story.data?.stories[0];
  return (
    <>
      <section className="home-head">
        <svg className="home-curl" viewBox="0 0 520 440" aria-hidden="true"><path d="M20 420C250 400 440 330 420 210C405 120 250 150 270 70" fill="none" stroke="#fff" strokeOpacity=".22" strokeWidth="34" strokeLinecap="round" /><circle cx="272" cy="66" r="38" fill="#FF7A1A" /></svg>
        <h1>Which player do you want to know about?</h1>
        <p>See what anyone in Europe's top five leagues is good at and what they are worth. You don't need to know any stats: every number is explained.</p>
        <PlayerSearch placeholder="Type a player or a club" label="Search players and clubs" onPick={(p) => nav(`/player/${enc(p)}`)} onClub={(c) => nav(`/team/${enc(c)}`)} />
        <div className="chips"><span>{recent.length ? "Carry on with" : "Try"}</span>{(recent.length ? recent : EXAMPLES).map((p) => <Link key={p} className="chip ghost" to={`/player/${enc(p)}`}>{p}</Link>)}</div>
      </section>

      <div className="home-now">
        <Now place={PLACES.play} tone="pitch" kicker="Daily games" title="Four quick games, new every day" text="Name the mystery player, sort the squad, fill the grid. Legends included." go="Play" />
        <Now place={PLACES.race} tone="night" kicker="Ballon d'Or race" title={first ? `${first.stattrick_player ?? first.player_name} is in front` : race.loading ? null : "Who is having the best season?"} text={next?.length ? `${next.join(" and ")} ${next.length > 1 ? "are" : "is"} next in our ranking of the season so far.` : "Our ranking of the season so far."} go="See the race" />
        <Now place={PLACES.stories} to={top && `/stories?story=${enc(top.id)}`} tone="orange" kicker="Story from the numbers" title={top ? top.hook : story.loading ? null : "What do the numbers say this week?"} text={`${story.data && story.data.stories.length > 1 ? `One of ${story.data.stories.length} stories` : "Stories"} you can save as a picture or a clip.`} go="Read it" />
      </div>

      <Tools title="What do you want to do?" />
    </>
  );
}

/** Every page as a link, by the question it answers. */
export function Tools({ title }: { title: string }) {
  return (
    <section className="home-tools" aria-labelledby="tools">
      <h2 id="tools">{title}</h2>
      <div className="tool-groups">
        {TOOLS.map((g) => (
          <div key={g.name}>
            <h3>{g.name}</h3>
            {g.items.map((p) => <Link key={p.to} to={p.to} className="tool"><b>{p.name}</b><span>{p.ask}</span></Link>)}
          </div>
        ))}
      </div>
    </section>
  );
}

/** One live card; title null while it loads. */
function Now({ place, to, tone, kicker, title, text, go }: { place: Place; to?: string; tone: string; kicker: string; title: ReactNode; text: string; go: string }) {
  return (
    <Link to={to ?? place.to} className={`now ${tone}`}>
      <span className="now-kicker">{kicker}</span>
      {title === null ? <span className="skel" role="status" aria-label="Loading" style={{ height: 56 }} /> : <strong>{title}</strong>}
      <span className="now-text">{text}</span>
      <span className="now-go">{go} <span aria-hidden="true">→</span></span>
    </Link>
  );
}
