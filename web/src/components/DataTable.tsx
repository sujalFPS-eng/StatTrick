import { Link } from "react-router-dom";
import { enc, type Row } from "../lib/api";
import { cell, isNumericCol, label } from "../lib/format";

interface Props {
  rows: Row[];
  cols: string[];
  headers?: Record<string, string>;
  caption?: string;
  signed?: string[];          // columns coloured green when positive, red when negative
}

export default function DataTable({ rows, cols, headers = {}, caption, signed = [] }: Props) {
  const present = cols.filter((c) => rows.some((r) => c in r));
  return (
    <div className="table-wrap">
      <table>
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr>{present.map((c) => <th key={c} className={isNumericCol(c) ? "num" : ""} scope="col">{headers[c] ?? label(c)}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.player ?? i}`}>
              {present.map((c) => {
                const v = r[c];
                const cls = [isNumericCol(c) ? "num" : "",
                  signed.includes(c) && typeof v === "number" ? (v > 0 ? "pos" : v < 0 ? "neg" : "") : ""].join(" ");
                return (
                  <td key={c} className={cls}>
                    {c === "player" && typeof v === "string" ? <Link to={`/player/${enc(v)}`}>{v}</Link> : cell(c, v)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Download rows as CSV (raw numbers, labelled headers). */
export function downloadCsv(rows: Row[], cols: string[], filename: string) {
  const esc = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const text = [cols.map((c) => esc(label(c))).join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}
