import { useContext, useState, type ReactNode } from "react";
import type { Row } from "../lib/api";
import DataTable from "./DataTable";
import { ShareContext, type ShareSpec } from "./share/types";

interface Props {
  title: string;
  /** What the chart answers, or its finding in one sentence. */
  question?: ReactNode;
  /** Small print under the chart: where the numbers come from and how recent they are. */
  source?: ReactNode;
  /** The same numbers as a table, behind a "Table" button. Rows with columns, or your own markup. */
  table?: { rows: Row[]; cols: string[]; headers?: Record<string, string> } | ReactNode;
  /** Offers the chart to the vertical export, once ShareStudio is mounted. */
  share?: ShareSpec;
  /** Extra controls beside Table and Share. */
  actions?: ReactNode;
  busy?: boolean; className?: string; style?: React.CSSProperties;
  children: ReactNode;
}
const isRows = (t: Props["table"]): t is { rows: Row[]; cols: string[]; headers?: Record<string, string> } => !!t && typeof t === "object" && "rows" in t && "cols" in t;

export default function ChartCard({ title, question, source, table, share, actions, busy = false, className = "", style, children }: Props) {
  const [asTable, setAsTable] = useState(false);
  const open = useContext(ShareContext);
  return (
    <section className={`card chart-card ${className}`} style={style} aria-busy={busy}>
      <div className="chart-head">
        <div><h2>{title}</h2>{question && <p>{question}</p>}</div>
        <div className="chart-actions">
          {actions}
          {table && <button type="button" className="btn-sm" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>{asTable ? "Chart" : "Table"}</button>}
          {share && open && <button type="button" className="btn-sm primary" onClick={() => open(share)}>Share / video</button>}
        </div>
      </div>
      <div className={busy ? "busy" : undefined}>{asTable && table ? (isRows(table) ? <DataTable {...table} caption={title} /> : table) : children}</div>
      {source && <div className="small muted">{source}</div>}
    </section>
  );
}
