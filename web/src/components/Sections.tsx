import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useLocation, useSearchParams } from "react-router-dom";

export interface Section {
  /** In the address as ?tab=key. */
  key: string; name: string;
  /** Card ids inside, so a shared link such as /player/Pedri#value opens the tab that holds the card. */
  ids?: string[];
  body: ReactNode;
}

/** A long page in tabs: one part on screen at a time, nothing removed. The open tab lives in the address. */
export default function Sections({ of, label }: { of: (Section | false | null | undefined)[]; label: string }) {
  const tabs = of.filter((s): s is Section => !!s), base = useId(), bar = useRef<HTMLDivElement>(null);
  const [sp, setSp] = useSearchParams(), hash = useLocation().hash.slice(1), asked = sp.get("tab");
  const want = tabs.find((t) => hash && t.ids?.includes(hash))?.key ?? tabs.find((t) => t.key === asked)?.key;
  // kept here too: changing a filter rewrites the address without its #card, and the tab must stay
  const [kept, setKept] = useState(want);
  useEffect(() => { if (want) setKept(want); }, [want]);
  // and written back, so a reload or a copied address opens the same tab
  const lost = !hash && !want && !!kept && kept !== tabs[0]?.key && tabs.some((t) => t.key === kept);
  useEffect(() => { if (lost) setSp((q) => { q.set("tab", kept!); return q; }, { replace: true }); }, [lost]);      // eslint-disable-line react-hooks/exhaustive-deps
  const now = tabs.find((t) => t.key === (want ?? kept)) ?? tabs[0];
  useEffect(() => {
    const b = bar.current, on = b?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (b && on) b.scrollLeft = on.offsetLeft - (b.clientWidth - on.offsetWidth) / 2;
  }, [now?.key]);
  // from far down a long tab, the next one starts at its top; a link to one card scrolls to that card by itself
  const root = useRef<HTMLDivElement>(null), last = useRef(now?.key);
  useEffect(() => {
    if (last.current === now?.key) return;
    last.current = now?.key;
    const top = root.current?.getBoundingClientRect().top ?? 0;
    // the same when the tabs sit so low on a phone that the new part would open below the screen
    if (!window.location.hash && (top < 0 || top > window.innerHeight * 0.45)) root.current?.scrollIntoView({ block: "start" });
  }, [now?.key]);
  if (!now) return null;
  if (tabs.length === 1) return <div className="stack">{now.body}</div>;

  const go = (key: string) => {
    setKept(key);
    setSp((q) => { if (key === tabs[0].key) q.delete("tab"); else q.set("tab", key); return q; }, { replace: true, preventScrollReset: true });
  };
  const keys = (e: React.KeyboardEvent) => {
    const i = tabs.indexOf(now), to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const t = tabs[(to + tabs.length) % tabs.length];
    go(t.key);
    document.getElementById(`${base}-${t.key}`)?.focus({ preventScroll: true });
  };
  return (
    <div className="sections" ref={root}>
      <div className="tabs" role="tablist" aria-label={label} ref={bar} onKeyDown={keys}>
        {tabs.map((t) => (
          <button key={t.key} type="button" role="tab" id={`${base}-${t.key}`} aria-selected={t === now} aria-controls={`${base}-panel`} tabIndex={t === now ? 0 : -1} onClick={() => go(t.key)}>{t.name}</button>
        ))}
      </div>
      <div className="stack" role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-${now.key}`} key={now.key}>{now.body}</div>
    </div>
  );
}
