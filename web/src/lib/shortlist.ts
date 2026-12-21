import { useEffect, useState } from "react";

const KEY = "stattrick.shortlist";
const listeners = new Set<(v: string[]) => void>();

function read(): string[] {
  try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch { return []; }
}
function write(v: string[]) {
  localStorage.setItem(KEY, JSON.stringify(v));
  listeners.forEach((f) => f(v));
}

/** The shortlist lives in this browser (no login), like the Streamlit app's session list. */
export function useShortlist() {
  const [list, setList] = useState<string[]>(read);
  useEffect(() => { listeners.add(setList); return () => { listeners.delete(setList); }; }, []);
  return {
    list,
    has: (p: string) => list.includes(p),
    add: (names: string[]) => write([...list, ...names.filter((n) => !list.includes(n))]),
    remove: (names: string[]) => write(list.filter((n) => !names.includes(n))),
  };
}
