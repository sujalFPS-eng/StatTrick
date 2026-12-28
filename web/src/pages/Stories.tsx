import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { enc, url, useApi, type Row, type Stories as S, type Story, type StoryKind } from "../lib/api";
import { eur, monthYear, season, short } from "../lib/format";
import { StoryChart } from "../components/charts";
import ChartCard from "../components/ChartCard";
import DataTable from "../components/DataTable";
import PageHeader, { Freshness } from "../components/PageHeader";
import { EmptyState, ErrorBox, Skeleton } from "../components/Status";
import TryPlayer from "../components/share/TryPlayer";

const KINDS: Record<StoryKind, string> = {
  underpriced_u23: "Prices", big_price_gap: "Prices", hot: "Finishing", cold: "Finishing", clone: "Lookalikes", club_premium: "Clubs",
  riser: "Forecasts", faller: "Forecasts", young_league: "Prices", oldest_squad: "Clubs", youngest_squad: "Clubs",
};
const dated = (s: Story) => (s.as_of && /^\d{4}-\d{2}-\d{2}$/.test(s.as_of) ? `Market prices: ${monthYear(s.as_of)}` : `Stats: ${(s.as_of ?? "this season").replace(/^\d{4}-\d{4}/, season)}`);
const from = (s: Story) => ({ value: "FotMob and Transfermarkt prices, StatTrick forecast", scatter: "FotMob stats", swarm: "FBref and FotMob", butterfly: "FBref, Understat and FotMob" } as Record<string, string>)[s.chart.type] ?? "Market prices: FotMob and Transfermarkt averaged, estimates by StatTrick";
const OPEN: [string, string][] = [["/player", "Open player"], ["/compare", "Full comparison"], ["/team", "See the squad"], ["/screener", "Find more bargains"], ["/ballon-dor", "Open the race"]];
const openText = (s: Story) => OPEN.find(([p]) => s.link.startsWith(p))?.[1] ?? "Open";

const WORDS: Partial<Record<Story["chart"]["type"], string[]>> = { dumbbell: ["actual_value_m", "predicted_value_m"], scatter: ["chances", "xg_per90", "xag_per90"], bars: ["pred_value_low_m"], butterfly: ["rank100", "similarity"] };
const HOW: Partial<Record<Story["chart"]["type"], string>> = {
  dumbbell: "One dot is the market price, the other is our estimate. The longer the line between them, the bigger the gap.",
  scatter: "Every dot is one player. On the line, they have exactly the goals and assists their chances deserved. Above it they have more, below it fewer.",
  butterfly: "The longer bar wins the row. Bars of about the same length mean the two play alike.",
  swarm: "Every dot is one player.",
};

/** The same idea in Chart Studio, where the viewer can swap in their own player. */
function remix(s: Story): string {
  const q = s.players.map((p) => `player=${enc(p)}`).join("&");
  if (!q) return "/studio";
  return `/studio?${q}&${s.chart.type === "butterfly" ? "chart=butterfly" : s.chart.type === "value" ? "chart=value" : s.chart.type === "scatter" ? "stat=xg_per90&stat=gls_per90&chart=scatter" : "chart=pizza"}&shared=1`;
}

function table({ chart: c }: Story): { rows: Row[]; cols: string[]; headers: Record<string, string> } {
  switch (c.type) {
    case "dumbbell": return { rows: c.rows.map((r) => ({ name: r.name, sub: r.sub ?? null, a_m: r.a, b_m: r.b })), cols: ["name", "sub", "a_m", "b_m"], headers: { name: "Name", sub: "Club", a_m: c.a_label, b_m: c.b_label } };
    case "scatter": return { rows: c.points.map((p) => ({ name: p.name, sub: p.sub ?? null, x: +p.x.toFixed(1), y: p.y })), cols: ["name", "sub", "x", "y"], headers: { name: "Player", sub: "Club", x: c.x_label, y: c.y_label } };
    case "butterfly": return { rows: c.rows.map((r) => ({ name: short(r.stat), l: r.l, r: r.r })), cols: ["name", "l", "r"], headers: { name: "Out of 100", l: c.left, r: c.right } };
    case "value": return { rows: c.series.flatMap((s) => [...s.points.map((p) => ({ when: monthYear(p.date), price: eur(p.value) })), ...(s.forecast ? [{ when: `${monthYear(s.forecast.date)} (forecast)`, price: eur(s.forecast.value) }] : [])]).reverse(), cols: ["when", "price"], headers: { when: "Date", price: "Market price" } };
    case "bars": return { rows: c.rows.map((r) => ({ ...r })), cols: ["name", "value"], headers: { name: "League", value: c.value_label } };
    case "swarm": return { rows: [...c.points].sort((a, b) => b.x - a.x).map((p) => ({ player: p.player, x: +p.x.toFixed(1) })), cols: ["player", "x"], headers: { x: c.x_label ?? "" } };
  }
}

export default function Stories() {
  const res = useApi<S>(url("/stories")), [sp, setSp] = useSearchParams(), [kind, setKind] = useState("");
  const all = res.data?.stories ?? [], kinds = [...new Set(all.map((s) => KINDS[s.kind] ?? "Other"))];
  const asked = sp.get("story"), shared = all.find((s) => s.id === asked);
  const card = (s: Story) => (
    <ChartCard key={s.id} className={`story${s === shared ? " story-shared" : ""}`} title={s.hook} question={s.detail} source={<>{s.caveat && <>{s.caveat}<br /></>}{from(s)} · {dated(s)}</>} words={WORDS[s.chart.type]} read={HOW[s.chart.type]} table={<DataTable {...table(s)} caption={s.hook} />}
               actions={<><Link className="btn-sm" to={remix(s)}>Make your own</Link><Link className="btn-sm" to={s.link}>{openText(s)}</Link></>}
               share={{ hook: s.hook, source: from(s), asOf: dated(s), path: `/stories?story=${enc(s.id)}`, fileName: `stattrick-${s.id.replace(/_/g, "-")}`, render: (p) => <StoryChart chart={s.chart} {...p} /> }}>
      <StoryChart chart={s.chart} />
    </ChartCard>
  );
  return (
    <>
      <PageHeader title="Stories" tone="orange" motif="circle" actions={<Freshness />}
                  finding={res.data ? `${all.length} football stories the numbers tell right now. Save any of them as a picture or a clip.` : res.error ? undefined : null} />
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!res.data && !res.error && <Skeleton shape="cards" />}
      {res.data && !all.length && <EmptyState action={<Link className="btn" to="/studio">Open Chart Studio</Link>}>No story stands out in the data yet.</EmptyState>}
      {asked && res.data && !shared && <div className="notice">That story has changed since the link was made: the numbers are updated weekly. These are the current ones.</div>}
      {shared && <>{card(shared)}<TryPlayer title="Your turn" /><div className="more-head"><h2>More stories</h2><button type="button" className="btn-sm" onClick={() => setSp({})}>Show all together</button></div></>}
      {kinds.length > 1 && (
        <div className="chips" role="group" aria-label="Kind of story">
          {["", ...kinds].map((k) => <button key={k} type="button" className={`chip toggle${kind === k ? " on" : ""}`} aria-pressed={kind === k} onClick={() => setKind(k)}>{k || "All"}</button>)}
        </div>
      )}
      <div className="story-grid">{all.filter((s) => s !== shared && (!kind || KINDS[s.kind] === kind)).map(card)}</div>
      {all.length > 0 && !shared && <TryPlayer title="Got a different player in mind?" />}
    </>
  );
}
