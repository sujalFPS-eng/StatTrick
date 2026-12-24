import { useCallback, useEffect, useRef, useState, type ComponentType, type ReactNode } from "react";
import { ShareContext, type ShareSpec } from "./types";
import type { StudioProps } from "./ShareStudio";

/** Gives every ChartCard its Share button. The export dialog is only downloaded on the first click. */
export default function ShareProvider({ children }: { children: ReactNode }) {
  const [spec, setSpec] = useState<ShareSpec | null>(null);
  const [Studio, setStudio] = useState<ComponentType<StudioProps> | null>(null);
  const [failed, setFailed] = useState(false);
  const from = useRef<HTMLElement | null>(null);
  const open = useCallback((s: ShareSpec) => {
    from.current = document.activeElement as HTMLElement | null;
    setFailed(false); setSpec(s);
    import("./ShareStudio").then((m) => setStudio(() => m.default), () => { setFailed(true); setSpec(null); });
  }, []);
  const close = useCallback(() => setSpec(null), []);
  useEffect(() => { if (!spec) from.current?.focus(); }, [spec]);           // only once the dialog is gone: until then the page can't take focus
  return (
    <ShareContext value={open}>
      {children}
      {spec && Studio && <Studio spec={spec} onClose={close} />}
      <div role="status" className={failed || (spec && !Studio) ? "share-toast" : "sr-only"}>
        {failed ? <>The export couldn't load. Check your connection and reload the page. <button type="button" className="btn-sm" onClick={() => setFailed(false)}>OK</button></> : spec && !Studio ? "Opening the export…" : ""}
      </div>
    </ShareContext>
  );
}
