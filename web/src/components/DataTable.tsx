import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { enc, type Row } from "../lib/api";
import Words from "./Words";
import { cell, eurSigned, HINTS, isNumericCol, label, POS_SHORT, posName } from "../lib/format";

type Sort = { col: string; dir: "asc" | "desc" };
interface Props {
  rows: Row[];
  /** The first column stays put when the table scrolls. A "squad" column folds under the player's name. */
  cols: string[];
  headers?: Record<string, string>;
  caption?: string;
  /** Columns where the sign matters: blue with "+", orange with "−". */
  signed?: string[];
  /** Clickable headers; on by default. Blanks always sort last. */
  sort?: boolean;
  /** Set this to say how the rows are already sorted (or to sort them). */
  initialSort?: Sort;
  /** Column -> value of a full bar. Signed columns draw from a centre line. */
  bars?: Record<string, number>;
  sticky?: boolean;
  /** Columns kept behind "More columns". */
  hidden?: string[];
  /** Up to 4 columns for phones, first one included; a tap on the row shows the rest. */
  phoneCols?: string[];
  /** Row numbers in the current order. */
  rank?: boolean;
  onRemove?: (player: string) => void;
  /** Checkbox column. */
  selected?: string[]; onSelect?: (player: string, on: boolean) => void;
  /** Own markup for a cell; return undefined for the default. */
  render?: Record<string, (r: Row) => ReactNode | undefined>;
  foldSquad?: boolean;
  /** Glossary terms behind this table's own columns; standard columns explain themselves. */
  words?: string[];
}

/** Whether a scrolling box is cut off on either side. */
export function useCut(dep: unknown, given?: React.RefObject<HTMLDivElement | null>) {
  const own = useRef<HTMLDivElement>(null), wrap = given ?? own, [cut, setCut] = useState({ l: false, r: false });
  const measure = () => {
    const e = wrap.current;
    if (e) { const l = e.scrollLeft > 2, r = e.scrollLeft + e.clientWidth < e.scrollWidth - 2; setCut((c) => (c.l === l && c.r === r ? c : { l, r })); }
  };
  useEffect(() => { measure(); const ro = new ResizeObserver(measure); if (wrap.current) ro.observe(wrap.current); return () => ro.disconnect(); }, [dep]);
  return { wrap, cut, measure, className: `table-box${cut.l ? " cut-l" : ""}${cut.r ? " cut-r" : ""}` };
}

/** true below 640px, where tables show at most 4 columns. */
function usePhone() {
  const q = "(max-width: 640px)", [on, set] = useState(() => matchMedia(q).matches);
  useEffect(() => { const m = matchMedia(q), f = () => set(m.matches); m.addEventListener("change", f); return () => m.removeEventListener("change", f); }, []);
  return on;
}

/** How many columns to drop so the table fits its box: one more after each draw that is still too wide, none again when the box resizes. */
function useDrop(wrap: React.RefObject<HTMLDivElement | null>, most: number, key: string) {
  const [width, setWidth] = useState(0), [state, set] = useState({ key: "", drop: 0 });
  const now = `${key} ${width}`, drop = state.key === now ? state.drop : 0;
  useLayoutEffect(() => {
    const e = wrap.current;
    if (!e) return;
    const f = () => setWidth(e.clientWidth), ro = new ResizeObserver(f);
    f(); ro.observe(e);
    document.fonts?.ready.then(f);
    return () => ro.disconnect();
  }, [wrap]);
  useLayoutEffect(() => {
    const e = wrap.current;
    if (e && width && drop < most && e.scrollWidth > e.clientWidth + 1) set({ key: now, drop: drop + 1 });
  });
  return drop;
}

/** A long table starts with PAGE rows and a button for the next ones. One that is only a little longer is shown whole. */
const PAGE = 25, WHOLE = 40;

export default function DataTable({ rows, cols, headers = {}, caption, signed = [], sort = true, initialSort, bars = {}, sticky = true, hidden = [], phoneCols, rank, onRemove, selected, onSelect, render = {}, foldSquad = true, words = [] }: Props) {
  const [by, setBy] = useState<Sort | null>(initialSort ?? null);
  const [more, setMore] = useState(false);
  const [open, setOpen] = useState<string | null>(null), [upTo, setUpTo] = useState(PAGE);
  const phone = usePhone();
  useEffect(() => { setBy(initialSort ?? null); }, [initialSort?.col, initialSort?.dir]);     // eslint-disable-line react-hooks/exhaustive-deps

  const has = (c: string) => c in render || rows.some((r) => c in r);
  const fold = foldSquad && cols[0] === "player" && cols.includes("squad");
  const every = cols.filter((c) => has(c) && !(fold && c === "squad"));
  const wide = every.filter((c) => more || !hidden.includes(c));
  const main = (phoneCols ?? every.slice(0, 4)).filter((c) => every.includes(c)), start = phone ? main : wide;
  // too many columns for the box: the least important go behind the row's arrow. "More columns" is a request to scroll instead.
  const box = useRef<HTMLDivElement>(null), drop = useDrop(box, more && !phone ? 0 : Math.max(0, start.length - 3), `${start.join()} ${rows.length}`);
  const order = [...start.filter((c) => !main.includes(c)).reverse(), ...start.filter((c) => main.includes(c)).reverse()], gone = order.slice(0, drop);
  const shown = start.filter((c) => !gone.includes(c)), rest = phone || drop ? every.filter((c) => !shown.includes(c)) : [];
  const text = (c: string) => headers[c] ?? label(c);

  const sorted = useMemo(() => {
    if (!by) return rows;
    const k = by.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = a[by.col] ?? null, y = b[by.col] ?? null;
      if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
      return k * (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y)));
    });
  }, [rows, by]);
  const which = `${rows.length} ${rows[0]?.player} ${rows[rows.length - 1]?.player}`;          // other rows, not just the same ones in a new array
  useEffect(() => { setUpTo(PAGE); }, [which]);
  const paged = rows.length <= WHOLE ? sorted : sorted.slice(0, upTo), left = rows.length - paged.length;
  const click = (c: string) => setBy((s) => (s?.col === c ? { col: c, dir: s.dir === "desc" ? "asc" : "desc" } : { col: c, dir: isNumericCol(c) || typeof rows.find((r) => r[c] != null)?.[c] === "number" ? "desc" : "asc" }));

  // fade the side that is cut off, and let the keyboard scroll it
  const { cut, measure, className: boxClass } = useCut(`${shown.length} ${rows.length}`, box), wrap = box;

  const num = (c: string) => isNumericCol(c) || (rows.some((r) => typeof r[c] === "number") && !(c in render));
  const show = (c: string, r: Row): ReactNode => {
    const v = r[c], own = render[c]?.(r);
    if (own !== undefined) return own;
    if (c === "player" && typeof v === "string") return <Link to={`/player/${enc(v)}`}>{v}</Link>;
    if (c === "pos_clean" && v) return <abbr className="pos-chip" title={posName(v)}>{POS_SHORT[String(v)] ?? String(v)}</abbr>;
    const s = signed.includes(c), t = s && c.endsWith("_m") ? eurSigned(v) : s && typeof v === "number" && !c.endsWith("_pct") ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${cell(c, Math.abs(v))}` : cell(c, v);
    const body = s && typeof v === "number" ? <span className={v > 0 ? "pos" : v < 0 ? "neg" : ""}>{t}</span> : t;
    return bars[c] && typeof v === "number" ? <span className="bar-cell"><Bar v={v} max={bars[c]} signed={s} />{body}</span> : body;
  };
  const extra = (rank ? 1 : 0) + (onSelect ? 1 : 0) + (onRemove ? 1 : 0) + (rest.length ? 1 : 0);

  return (
    <div className={boxClass}>
      <div className="table-wrap" ref={wrap} onScroll={measure} {...((cut.l || cut.r) && { tabIndex: 0, role: "region", "aria-label": caption ?? "Table" })}>
        <table className={sticky ? "sticky" : ""}>
          {caption && <caption className="sr-only">{caption}</caption>}
          <thead><tr>
            {onSelect && <th scope="col"><span className="sr-only">Select</span></th>}
            {rank && <th scope="col" className="num">#</th>}
            {shown.map((c, i) => {
              const cls = [num(c) ? "num" : "", i === 0 ? "first" : "", c === "contract_years_left" ? "wrap" : ""].join(" ").trim();
              return (
                <th key={c} scope="col" className={cls} title={HINTS[c]} aria-sort={by?.col === c ? (by.dir === "asc" ? "ascending" : "descending") : undefined}>
                  {sort ? <button type="button" onClick={() => click(c)}>{text(c)}<span aria-hidden="true" className="arrow">{by?.col === c ? (by.dir === "asc" ? "▲" : "▼") : ""}</span></button> : text(c)}
                </th>
              );
            })}
            {rest.length > 0 && <th scope="col"><span className="sr-only">More</span></th>}
            {onRemove && <th scope="col"><span className="sr-only">Remove</span></th>}
          </tr></thead>
          <tbody>
            {paged.map((r, i) => {
              const id = String(r.player ?? i), isOpen = open === id;
              return (
                <Fragment key={id}>
                  <tr className={selected?.includes(id) ? "selected" : undefined}>
                    {onSelect && <td><input type="checkbox" aria-label={`Select ${id}`} checked={selected?.includes(id) ?? false} onChange={(e) => onSelect(id, e.target.checked)} /></td>}
                    {rank && <td className="num muted">{i + 1}</td>}
                    {shown.map((c, k) => (
                      <td key={c} className={[num(c) ? "num" : "", k === 0 ? "first" : ""].join(" ").trim()}>
                        {show(c, r)}{k === 0 && c === "player" && (fold || r.priced_at) && <small>{[fold && r.squad, r.priced_at && `priced at ${r.priced_at}`].filter(Boolean).join(" · ")}</small>}
                      </td>
                    ))}
                    {rest.length > 0 && <td className="num"><button type="button" className="icon-btn" aria-expanded={isOpen} aria-label={`More about ${id}`} onClick={() => setOpen(isOpen ? null : id)}>{isOpen ? "▴" : "▾"}</button></td>}
                    {onRemove && <td className="num"><button type="button" className="icon-btn" aria-label={`Remove ${id}`} onClick={() => onRemove(id)}>✕</button></td>}
                  </tr>
                  {isOpen && rest.length > 0 && <tr className="detail"><td colSpan={shown.length + extra}><dl>{rest.map((c) => <div key={c}><dt>{text(c)}</dt><dd>{show(c, r)}</dd></div>)}</dl></td></tr>}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      {rows.length > WHOLE && <div className="table-more"><span className="small muted" role="status">Showing {paged.length} of {rows.length}</span>
        {left > 0 && <button type="button" className="btn-sm" onClick={() => setUpTo(upTo + PAGE)}>Show {Math.min(PAGE, left)} more</button>}
        {left > 0 && <button type="button" className="btn-sm" onClick={() => setUpTo(rows.length)}>Show all</button>}</div>}
      {!phone && !drop && hidden.some((c) => every.includes(c)) && <button type="button" className="btn-sm" aria-expanded={more} onClick={() => setMore(!more)}>{more ? "Fewer columns" : "More columns"}</button>}
      <Words title="What the columns mean" of={[...every.filter((c) => c !== "min" || !headers.min), ...(every.some((c) => c.endsWith("_per90")) ? ["per90"] : []), ...words]} />
    </div>
  );
}

/** 56 by 6 bar. Signed: from a centre line, blue right and orange left. */
function Bar({ v, max, signed }: { v: number; max: number; signed: boolean }) {
  const f = Math.min(1, Math.abs(v) / (max || 1));
  return (
    <span className="mini-bar" aria-hidden="true">
      <span style={signed ? { left: v < 0 ? `${50 - f * 50}%` : "50%", width: `${f * 50}%`, background: v < 0 ? "var(--over)" : "var(--under)" } : { left: 0, width: `${f * 100}%`, background: "var(--s1)" }} />
      {signed && <i />}
    </span>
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
