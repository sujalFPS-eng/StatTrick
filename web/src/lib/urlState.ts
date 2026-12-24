import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

type Values = Record<string, string | number | boolean>;
type Wide<T> = { [K in keyof T]: T[K] extends boolean ? boolean : T[K] extends number ? number : T[K] extends string ? string : T[K] };
const parse = <T extends Values>(start: T, q: URLSearchParams): T => Object.fromEntries(Object.entries(start).map(([k, d]) => {
  const v = q.get(k);
  if (v === null) return [k, d];
  if (typeof d === "number") return [k, v !== "" && Number.isFinite(+v) ? +v : d];
  return [k, typeof d === "boolean" ? v === "1" : v];
})) as T;
const write = <T extends Values>(start: T, v: T, q: URLSearchParams) => {
  for (const k of Object.keys(start)) if (v[k] === start[k]) q.delete(k); else q.set(k, typeof v[k] === "boolean" ? (v[k] ? "1" : "0") : String(v[k]));
  return q;
};

/** Filters that live in the address, so a copied link, a reload and Back all show the same chart. Only what differs
 *  from `start` is written, a moment after the last change: Safari refuses more than 100 address changes in 10 seconds.
 *  `path` is the address of what is on screen now, for share links. */
export function useUrlState<S extends Values>(given: S) {
  type T = Wide<S>;
  const start = given as unknown as T;
  const [sp, setSp] = useSearchParams(), here = sp.toString(), mine = useRef(here);
  const [v, setV] = useState<T>(() => parse(start, sp));
  useEffect(() => { if (here !== mine.current) { mine.current = here; setV(parse(start, sp)); } }, [here]);       // eslint-disable-line react-hooks/exhaustive-deps -- Back, Forward or a link
  useEffect(() => {
    const next = write(start, v, new URLSearchParams(here)), s = next.toString();
    if (s === here) return;
    const id = setTimeout(() => { mine.current = s; setSp(next, { replace: true }); }, 250);
    return () => clearTimeout(id);
  }, [v, here]);                                     // eslint-disable-line react-hooks/exhaustive-deps
  const q = write(start, v, new URLSearchParams(here)).toString();
  return { v, set: (patch: Partial<T>) => setV((x) => ({ ...x, ...patch })), reset: () => setV(start), path: `${window.location.pathname}${q ? `?${q}` : ""}` };
}
