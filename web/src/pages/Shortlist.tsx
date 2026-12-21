import { Link } from "react-router-dom";
import { url, useApi, type Compare } from "../lib/api";
import { useShortlist } from "../lib/shortlist";
import DataTable, { downloadCsv } from "../components/DataTable";
import { ErrorBox, Loading } from "../components/Status";

const COLS = ["player", "squad", "pos_clean", "age_clean", "contract_years_left", "actual_value_m", "predicted_value_m", "surplus_value_m", "forecast_change_pct"];

export default function Shortlist() {
  const sl = useShortlist();
  // /compare returns full profiles for up to 4 players at a time, so fetch in chunks
  const chunks: string[][] = [];
  for (let i = 0; i < sl.list.length; i += 4) chunks.push(sl.list.slice(i, i + 4));
  return (
    <>
      <div className="page-title">
        <div><h1>Shortlist</h1><p>Saved in this browser. Add players from their page, the screener or Replace.</p></div>
        {sl.list.length > 0 && (
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            {sl.list.length >= 2 && <Link className="btn" to={`/compare?${sl.list.slice(0, 4).map((p) => `player=${encodeURIComponent(p)}`).join("&")}`}>Compare first {Math.min(4, sl.list.length)}</Link>}
            <button type="button" className="btn ghost" onClick={() => sl.remove(sl.list)}>Clear all</button>
          </div>
        )}
      </div>
      {sl.list.length === 0 ? <div className="state">Nothing saved yet.</div> : (
        <section className="card">
          {chunks.map((c, i) => <Chunk key={c.join("|")} names={c} header={i === 0} onRemove={(p) => sl.remove([p])} />)}
        </section>
      )}
    </>
  );
}

function Chunk({ names, header, onRemove }: { names: string[]; header: boolean; onRemove: (p: string) => void }) {
  const res = useApi<Compare>(url("/compare", { player: names }));
  if (res.loading) return <Loading />;
  if (res.error) return <ErrorBox error={res.error} />;
  const rows = res.data?.players ?? [];
  return (
    <>
      {header && <div><button type="button" className="btn ghost" onClick={() => downloadCsv(rows, COLS, "stattrick_shortlist.csv")}>Download CSV</button></div>}
      <DataTable rows={rows} cols={COLS} signed={["surplus_value_m", "forecast_change_pct"]} caption="Shortlisted players" />
      <div className="chips">{names.map((n) => <button key={n} type="button" className="chip" style={{ border: "none", cursor: "pointer" }} onClick={() => onRemove(n)}>Remove {n}</button>)}</div>
    </>
  );
}
