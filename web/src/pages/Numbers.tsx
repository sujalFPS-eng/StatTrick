import { useEffect, useState } from "react";
import { API_URL } from "../lib/api";
import { GAMES } from "../lib/nav";
import PageHeader from "../components/PageHeader";
import { ErrorBox, Skeleton } from "../components/Status";

interface Totals { days: { day: string; counts: Record<string, number> }[] }
const FROM: Record<string, string> = { instagram: "Instagram", tiktok: "TikTok", youtube: "YouTube", x: "X", google: "Google", reddit: "Reddit", linkedin: "LinkedIn", chat: "WhatsApp and other chats", other: "Other sites", direct: "Typed in, or not known" };
const DID: [string, string][] = [["chart", "Charts made"], ["picture", "Pictures saved"], ["clip", "Clips saved"], ...Object.entries(GAMES).map(([k, g]): [string, string] => [`game:${k}`, `${g.name} finished`]), ["game:1v1", "1v1 finished, per player"]];

/** How much the app is used. Only for whoever has the link: the key is the part after #, which browsers never send along by themselves. */
export default function Numbers() {
  const [key] = useState(() => window.location.hash.slice(1)), [data, setData] = useState<Totals | null>(null), [err, setErr] = useState(""), [again, setAgain] = useState(0);
  useEffect(() => {
    if (!key) return;
    setErr("");
    fetch(`${API_URL}/counts`, { headers: { "X-Numbers-Key": key } }).then(async (r) => {
      if (!r.ok) throw new Error(r.status === 404 ? "This link doesn't open the numbers. Check that you copied all of it." : "We can't reach the numbers right now. Try again in a minute.");
      setData(await r.json() as Totals);
    }).catch((e: Error) => setErr(e.message));
  }, [key, again]);
  const sum = (days: Totals["days"], name: string) => days.reduce((n, d) => n + (d.counts[name] ?? 0), 0), visits = (days: Totals["days"]) => Object.keys(FROM).reduce((n, k) => n + sum(days, `visit:${k}`), 0);
  const all = data?.days ?? [], from = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10), week = all.filter((d) => d.day > from(7)), month = all.filter((d) => d.day > from(30));
  const table = (caption: string, first: string, rows: [string, string][]) => (
    <section className="card">
      <h2>{caption}</h2>
      <div className="table-wrap"><table className="numbers"><thead><tr><th scope="col">{first}</th><th scope="col">Last 7 days</th><th scope="col">Last 30 days</th><th scope="col">Ever</th></tr></thead>
        <tbody>{rows.map(([k, name]) => <tr key={k}><th scope="row">{name}</th>{[week, month, all].map((d, i) => <td key={i}>{(k === "visits" ? visits(d) : sum(d, k)).toLocaleString("en-GB")}</td>)}</tr>)}</tbody></table></div>
    </section>
  );
  return (
    <>
      <PageHeader title="Numbers" tone="white" finding="How much StatTrick is used. Only people with this link can see it." />
      {!key && <div className="notice">This page only opens with its full private link. Check that you copied all of it.</div>}
      {err && <ErrorBox error={err} retry={() => setAgain((n) => n + 1)} />}
      {key && !data && !err && <Skeleton what="Adding it up" />}
      {data && <>
        {table("Where visits come from", "From", [["visits", "All visits"], ...Object.entries(FROM).map(([k, n]): [string, string] => [`visit:${k}`, n])])}
        {table("What people do", "What", DID)}
        <section className="card">
          <h2>Day by day</h2>
          <div className="table-wrap"><table className="numbers"><thead><tr><th scope="col">Day</th><th scope="col">Visits</th><th scope="col">Charts</th><th scope="col">Pictures and clips</th><th scope="col">Games</th></tr></thead>
            <tbody>{all.slice(0, 60).map((d) => <tr key={d.day}><th scope="row">{d.day}</th><td>{visits([d])}</td><td>{sum([d], "chart")}</td><td>{sum([d], "picture") + sum([d], "clip")}</td><td>{DID.filter(([k]) => k.startsWith("game:")).reduce((n, [k]) => n + sum([d], k), 0)}</td></tr>)}</tbody></table></div>
          <p className="small muted">A visit is one browser tab, so one person can count more than once. Days are in UTC. Page views and countries are on <a href="https://vercel.com/stattrick/stattrick/analytics">Vercel</a>, for the last month.</p>
        </section>
      </>}
    </>
  );
}
