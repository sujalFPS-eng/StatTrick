import type { ReactNode } from "react";

/** Grey blocks shaped like what is coming. First load only: on a refetch keep the old content inside <Busy>. */
export function Skeleton({ shape = "chart", height = 300, what = "Loading" }: { shape?: "chart" | "table" | "line" | "cards"; height?: number; what?: string }) {
  return (
    <div role="status" className={`skel-${shape}`}>
      <span className="sr-only">{what}…</span>
      {shape === "chart" ? <div className="skel" style={{ height }} />
        : shape === "line" ? <div className="skel" style={{ height: 22, maxWidth: 420 }} />
        : Array.from({ length: shape === "table" ? 8 : 3 }, (_, i) => <div key={i} className="skel" style={{ height: shape === "table" ? 32 : 160 }} />)}
    </div>
  );
}

/** Dims the last render while a new one loads. */
export const Busy = ({ on, children }: { on: boolean; children: ReactNode }) => <div className={`stack${on ? " busy" : ""}`} aria-busy={on}>{children}</div>;

export function Loading({ what = "Loading" }: { what?: string }) {
  return <section className="card"><Skeleton what={what} /></section>;
}

/** One sentence and the button that fixes it. */
export function EmptyState({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return <div className="state"><p>{children}</p>{action}</div>;
}

export function ErrorBox({ error, retry }: { error: string; retry?: () => void }) {
  return (
    <div className="notice" role="alert">
      Couldn't load this: {error.replace(/\.$/, "")}. The data server may be waking up; try again in a few seconds.
      {retry && <div style={{ marginTop: 10 }}><button type="button" className="btn-sm" onClick={retry}>Try again</button></div>}
    </div>
  );
}
