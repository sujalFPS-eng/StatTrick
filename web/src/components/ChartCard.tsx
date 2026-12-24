import { useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { Row } from "../lib/api";
import DataTable from "./DataTable";
import Words from "./Words";
import { ShareContext, type ShareSpec } from "./share/types";

interface Props {
  title: string;
  /** Anchor for shared links: /team/Arsenal#money opens at this card. */
  id?: string;
  /** What the chart answers, or its finding in one sentence. */
  question?: ReactNode;
  /** How to read the chart, in one or two sentences, and the glossary terms on it. Shown on request under the chart. */
  read?: string; words?: string[];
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

/** Scrolls to the card a shared link points at, and holds it there while the cards above it load, until the reader moves. */
function useArrive(id?: string) {
  const ref = useRef<HTMLElement>(null), [here, setHere] = useState(false);
  useEffect(() => {
    if (!id || window.location.hash !== `#${id}`) return;
    const go = () => ref.current?.scrollIntoView({ block: "start" }), ro = new ResizeObserver(go), moves = ["wheel", "touchstart", "pointerdown", "keydown"];
    const stop = () => { ro.disconnect(); clearTimeout(id2); moves.forEach((m) => window.removeEventListener(m, stop)); };
    const id2 = setTimeout(stop, 4000);
    ro.observe(document.body);
    moves.forEach((m) => window.addEventListener(m, stop, { passive: true }));
    setHere(true); go();
    return stop;
  }, [id]);
  return [ref, here] as const;
}

export default function ChartCard({ title, id, question, read, words, source, table, share, actions, busy = false, className = "", style, children }: Props) {
  const [asTable, setAsTable] = useState(false);
  const open = useContext(ShareContext), [ref, here] = useArrive(id);
  return (
    <section ref={ref} id={id} className={`card chart-card${here ? " arrived" : ""} ${className}`} style={style} aria-busy={busy}>
      <div className="chart-head">
        <div><h2>{title}</h2>{question && <p>{question}</p>}</div>
        <div className="chart-actions">
          {actions}
          {table && <button type="button" className="btn-sm" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>{asTable ? "Chart" : "Table"}</button>}
          {share && open && <button type="button" className="btn-sm share-btn" onClick={() => open(share)}>Share / video</button>}
        </div>
      </div>
      <div className={busy ? "busy" : undefined}>{asTable && table ? (isRows(table) ? <DataTable {...table} caption={title} /> : table) : children}</div>
      <Words title="How to read this" read={read} of={words} />
      {source && <div className="small muted">{source}</div>}
    </section>
  );
}
