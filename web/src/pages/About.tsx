import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import { ErrorBox, Skeleton } from "../components/Status";
import { url, useApi } from "../lib/api";
import { CONTACT, MAKER } from "../lib/nav";
import { testResults, type Tests } from "../lib/results";

/** Who built StatTrick, for a visitor who may be hiring. The test results come from the models' own files, see lib/results.ts. */
export default function About() {
  const res = useApi<Tests>(url("/methodology")), results = res.data ? testResults(res.data) : [];
  return (
    <>
      <PageHeader title={`Built by ${MAKER}`} tone="night" motif="circle" eyebrow="Who built this" finding="I'm a data scientist who wants to work in football. StatTrick is how I show what I can do."
        actions={CONTACT && <a className="btn" href={CONTACT}>Message me on LinkedIn</a>} />
      <section className="card prose">
        <h2>The problem</h2>
        <p>Every club asks the same things. Is this player worth the price? Who plays like him and costs less? Would he suit us? The numbers to help with that exist, but they are spread over many sites and hard to read without code. StatTrick puts them in one place, in plain words, for anyone.</p>
      </section>
      <section className="card">
        <h2>How it works</h2>
        <div className="explain">
          <div><h3>Price estimates</h3><p>Machine learning models, one of them a neural network I built for this, learn what age, minutes, performance, position and league usually cost. The gap to the market price shows who may be a bargain.</p></div>
          <div><h3>Similar players</h3><p>Each player gets a profile of what they do in a full match and where on the pitch they do it, compared with others in their position, with part of what their team adds taken out. The computer learned which stats say most about a player from how players looked one season to the next. The closest profiles play the most alike, so a club can look for the same style at a lower price.</p></div>
          <div><h3>Club fit</h3><p>A model learned from past transfers which clubs tend to sign which players: by style, by price level and by ties such as knowing the league.</p></div>
        </div>
        <p className="small muted" style={{ margin: "14px 0 0" }}>The stats update every day by themselves, and the prices every week. <Link to="/methodology">How it works</Link> has the full method.</p>
      </section>
      <section className="card">
        <h2>Is any of it right?</h2>
        <p style={{ marginTop: 0 }}>These are the latest test results. They change when the models do.</p>
        {res.error && <ErrorBox error={res.error} retry={res.retry} />}
        {!res.data && !res.error && <Skeleton shape="cards" what="Loading the test results" />}
        <div className="explain results">{results.map((r) => <div key={r.key}><h3>{r.name}</h3><p className="figure"><b>{r.figure}</b> {r.means}</p><p>{r.how}</p></div>)}</div>
      </section>
      <section className="card prose">
        <h2>What it can't do</h2>
        <p>Market prices here are the average of FotMob's and Transfermarkt's estimates, not the fees clubs paid. Two stats, forward passes and forward runs, have not been published since 2024-25. And no number replaces watching the player: StatTrick gives you a name and something specific to check, and the decision stays yours.</p>
        <h2>See for yourself</h2>
        <div className="chips">
          <Link className="chip toggle" to="/replace?player=Rodri">Who could replace Rodri?</Link>
          <Link className="chip toggle" to={`/studio?ask=${encodeURIComponent("top 10 under 23 by expected assists")}`}>Type a question, get a chart</Link>
          <Link className="chip toggle" to="/ballon-dor">Who leads the Ballon d'Or race?</Link>
        </div>
      </section>
    </>
  );
}
