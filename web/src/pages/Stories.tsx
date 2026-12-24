import { useState } from "react";
import { Link } from "react-router-dom";
import { url, useApi, type Stories as S, type Story, type StoryKind } from "../lib/api";
import { monthYear } from "../lib/format";
import { StoryChart } from "../components/charts";
import ChartCard from "../components/ChartCard";
import PageHeader, { Freshness } from "../components/PageHeader";
import { EmptyState, ErrorBox, Skeleton } from "../components/Status";

const KINDS: Record<StoryKind, string> = {
  underpriced_u23: "Prices", big_price_gap: "Prices", hot: "Finishing", cold: "Finishing", clone: "Lookalikes", club_premium: "Clubs",
  riser: "Forecasts", faller: "Forecasts", young_league: "Prices", oldest_squad: "Clubs", youngest_squad: "Clubs",
};
const dated = (s: Story) => (s.as_of && /^\d{4}-\d{2}-\d{2}$/.test(s.as_of) ? `Values: ${monthYear(s.as_of)}` : `Stats: ${s.as_of ?? "this season"}`);

/** Story ideas for videos. Phase 1 version: phase 2 adds the vertical export. */
export default function Stories() {
  const res = useApi<S>(url("/stories"));
  const [kind, setKind] = useState("");
  const all = res.data?.stories ?? [], kinds = [...new Set(all.map((s) => KINDS[s.kind] ?? "Other"))];
  return (
    <>
      <PageHeader title="Stories" tone="orange" motif="circle" actions={<Freshness />}
                  finding={res.data ? `${all.length} football stories in the numbers right now, each with its chart.` : res.error ? undefined : null} />
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!res.data && !res.error && <Skeleton shape="cards" />}
      {res.data && !all.length && <EmptyState action={<Link className="btn" to="/studio">Open Chart Studio</Link>}>No story stands out in the data yet.</EmptyState>}
      {kinds.length > 1 && (
        <div className="chips" role="group" aria-label="Kind of story">
          {["", ...kinds].map((k) => <button key={k} type="button" className={`chip toggle${kind === k ? " on" : ""}`} aria-pressed={kind === k} onClick={() => setKind(k)}>{k || "All"}</button>)}
        </div>
      )}
      <div className="grid wide">
        {all.filter((s) => !kind || KINDS[s.kind] === kind).map((s) => (
          <ChartCard key={s.id} title={s.hook} question={s.detail} source={[s.caveat, dated(s)].filter(Boolean).join(" ")}
                     actions={<Link className="btn-sm" to={s.link}>Open</Link>}
                     share={{ hook: s.hook, source: "FBref, Understat, Transfermarkt", asOf: dated(s), path: s.link, fileName: `stattrick-${s.id}`, render: (p) => <StoryChart chart={s.chart} {...p} /> }}>
            <StoryChart chart={s.chart} />
          </ChartCard>
        ))}
      </div>
    </>
  );
}
