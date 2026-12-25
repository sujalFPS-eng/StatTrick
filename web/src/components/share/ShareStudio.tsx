import { useCallback, useEffect, useRef, useState } from "react";
import { useDebounced } from "../../lib/api";
import { count } from "../../lib/count";
import { ADDRESS } from "../../lib/nav";
import { chartHost, H, SECONDS, W, type Scene, type Theme } from "./frame";
import { clipType, record } from "./record";
import type { ShareSpec } from "./types";

export interface StudioProps { spec: ShareSpec; onClose: () => void }
const END_LINE = `Make your own chart: ${ADDRESS}`, KEPT = "stattrick.endline";
const keptLine = (standard: string) => { try { return localStorage.getItem(KEPT) ?? standard; } catch { return standard; } };
const keepLine = (s: string, standard: string) => { try { if (s === standard) localStorage.removeItem(KEPT); else localStorage.setItem(KEPT, s); } catch { /* private mode */ } };
const slug = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 50) || "chart";
const size = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.round(b / 1000)} KB`);
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Turns any chart into a vertical still or a six-second clip. What the preview shows is exactly what is saved. */
export default function ShareStudio({ spec, onClose }: StudioProps) {
  const [hook, setHook] = useState(spec.hook), standard = spec.endLine ?? END_LINE, [endLine, setEndLine] = useState(() => keptLine(standard));
  const [theme, setTheme] = useState<Theme>("light"), [format, setFormat] = useState<"image" | "clip">("image");
  const [scene, setScene] = useState<Scene | null>(null), [moving, setMoving] = useState(false);
  const [busy, setBusy] = useState<null | number>(null), [err, setErr] = useState<string | null>(null), [link, setLink] = useState("");
  const [saved, setSaved] = useState<File | null>(null);
  const [clip] = useState(clipType);
  const dialog = useRef<HTMLDialogElement>(null), canvas = useRef<HTMLCanvasElement>(null), raf = useRef(0), job = useRef<AbortController | null>(null);
  const [host, setHost] = useState<ReturnType<typeof chartHost> | null>(null);
  const text = useDebounced(hook, 200), end = useDebounced(endLine, 200);

  useEffect(() => {
    dialog.current?.showModal();
    const h = chartHost(), page = document.documentElement, was = page.style.overflow;
    page.style.overflow = "hidden";
    setHost(h);
    return () => { h.close(); job.current?.abort(); cancelAnimationFrame(raf.current); page.style.overflow = was; };
  }, []);

  const paint = useCallback((s: Scene, t: number) => { const c = canvas.current?.getContext("2d"); if (c) s.paint(c, t); }, []);
  const play = useCallback((s: Scene) => {
    cancelAnimationFrame(raf.current);
    let t0 = 0;
    const step = (now: number) => { t0 ||= now; const t = (now - t0) / 1000; paint(s, t); if (t < SECONDS) raf.current = requestAnimationFrame(step); };
    raf.current = requestAnimationFrame(step);
  }, [paint]);

  useEffect(() => {
    if (!host) return;
    let on = true;
    setErr(null); setSaved(null); setMoving(false);
    host.scene({ spec, hook: text, endLine: end, theme }).then((s) => {
      if (!on) return;
      cancelAnimationFrame(raf.current);
      setScene(s); paint(s, SECONDS);
    }).catch((e: Error) => on && (setScene(null), setErr(e.message)));
    return () => { on = false; };
  }, [host, spec, text, end, theme, paint]);

  useEffect(() => {
    if (!scene) return;
    setSaved(null);
    if (format === "image") { cancelAnimationFrame(raf.current); paint(scene, SECONDS); return; }
    let on = true;
    scene.animate(() => on).then(() => { if (on) { setMoving(true); if (!calm()) play(scene); } }).catch((e: Error) => on && setErr(e.message));
    return () => { on = false; };
  }, [scene, format, paint, play]);

  const save = async () => {
    const cv = canvas.current;
    if (!scene || !cv) return;
    cancelAnimationFrame(raf.current);
    setErr(null); setSaved(null); setBusy(0);
    const stop = job.current = new AbortController();
    try {
      let blob: Blob, ext: string;
      if (format === "clip" && clip) { blob = await record(cv, (t) => paint(scene, t), SECONDS, clip.mime, setBusy, stop.signal); ext = clip.ext; }
      else {
        paint(scene, SECONDS);
        blob = await new Promise<Blob>((ok, no) => cv.toBlob((b) => (b ? ok(b) : no(new Error("The image couldn't be made."))), "image/png")); ext = "png";
      }
      const file = new File([blob], `${spec.fileName ?? `stattrick-${slug(hook)}`}-${theme}.${ext}`, { type: blob.type });
      const href = URL.createObjectURL(file), a = document.createElement("a");
      a.href = href; a.download = file.name; a.click();
      setTimeout(() => URL.revokeObjectURL(href), 10_000);                                             // the download reads it first
      setSaved(file); count(ext === "png" ? "picture" : "clip");
    } catch (e) {
      if ((e as Error).name !== "AbortError") setErr((e as Error).message);
      if (canvas.current) paint(scene, SECONDS);
    } finally { setBusy(null); }
  };

  const address = new URL(spec.path ?? window.location.href, window.location.origin).href;
  const copy = async () => { try { await navigator.clipboard.writeText(address); setLink("copied"); } catch { setLink("manual"); } };
  const canSend = saved && navigator.canShare?.({ files: [saved] });
  const send = () => { if (saved) navigator.share({ files: [saved], title: hook }).catch(() => {}); };        // closing the share sheet isn't an error
  const working = busy !== null, ext = format === "image" ? "PNG" : clip?.ext.toUpperCase();
  const choice = <T extends string>(name: string, value: T, set: (v: T) => void, options: [T, string, boolean?][]) => (
    <fieldset className="share-choice" disabled={working}>
      <legend>{name}</legend>
      <div className="seg">{options.map(([v, l, off]) => <button key={v} type="button" aria-pressed={value === v} className={value === v ? "on" : ""} disabled={off} onClick={() => set(v)}>{l}</button>)}</div>
    </fieldset>
  );
  return (
    <dialog ref={dialog} className="share" aria-labelledby="share-title" onCancel={(e) => { e.preventDefault(); onClose(); }} onClick={(e) => e.target === e.currentTarget && !working && onClose()}
            onKeyDown={(e) => {
              if (e.key !== "Tab") return;
              const f = [...e.currentTarget.querySelectorAll<HTMLElement>("button:not(:disabled), textarea:not(:disabled), input:not(:disabled)")], i = f.indexOf(document.activeElement as HTMLElement);
              if (e.shiftKey ? i <= 0 : i === f.length - 1) { e.preventDefault(); f[e.shiftKey ? f.length - 1 : 0].focus(); }
            }}>
      <div className="share-body">
        <div className="share-view">
          <canvas ref={canvas} width={W} height={H} role="img" aria-label={`Preview: ${hook}. ${scene?.label ?? ""}`} />
          {!scene && !err && <div className="share-wait" role="status">Drawing the preview…</div>}
        </div>
        <div className="share-side">
          <div className="share-top"><h2 id="share-title">Share this chart</h2><button type="button" className="icon-btn" aria-label="Close" onClick={onClose}>✕</button></div>
          <label className="field">Hook
            <textarea rows={3} maxLength={160} value={hook} disabled={working} onChange={(e) => setHook(e.target.value)} />
          </label>
          {hook !== spec.hook && <button type="button" className="btn-sm" disabled={working} onClick={() => setHook(spec.hook)}>Back to the original hook</button>}
          {scene?.hookCut && <p className="small neg">Long hook: shorten it so it reads at a glance.</p>}
          <label className="field">End line
            <input type="text" maxLength={60} value={endLine} disabled={working} onChange={(e) => { setEndLine(e.target.value); keepLine(e.target.value, standard); }} />
            <span className="small muted" style={{ fontWeight: 400 }}>The last line of the picture. Change it if you like, and it stays for your next chart.{endLine !== standard && <> <button type="button" className="link-btn" disabled={working} onClick={() => { setEndLine(standard); keepLine(standard, standard); }}>Use the standard line</button></>}</span>
          </label>
          <div className="share-choices">
            {choice<Theme>("Look", theme, setTheme, [["light", "Light"], ["night", "Night"]])}
            {choice("Format", format, setFormat, [["image", "Image"], ["clip", `Clip, ${SECONDS} s`, !clip]])}
          </div>
          {!clip && <p className="small muted">This browser can't record clips. The image works, or open this page in a current Chrome, Edge or Safari.</p>}
          {format === "clip" && clip?.ext === "webm" && <p className="small muted">This browser records WebM, which YouTube accepts. For Instagram, use Chrome or Safari to get an MP4.</p>}
          {scene && !scene.fonts && <p className="small neg">StatTrick's fonts didn't load, so this uses a standard one. Check your connection and reopen this.</p>}
          {err && <p className="notice" role="alert">{err}</p>}
          <div className="share-actions">
            <button type="button" className="btn" disabled={!scene || working || (format === "clip" && !moving)} onClick={save}>
              {working && format === "clip" ? `Recording ${busy}%` : working ? "Saving…" : format === "clip" && !moving ? "Preparing the clip…" : `${format === "clip" ? "Record" : "Download"} ${ext}`}
            </button>
            {working && format === "clip" ? <button type="button" className="btn ghost" onClick={() => job.current?.abort()}>Stop</button>
              : format === "clip" && <button type="button" className="btn ghost" disabled={!moving} onClick={() => scene && play(scene)}>Play</button>}
            <button type="button" className="btn ghost" disabled={working} onClick={copy}>{link === "copied" ? "Link copied" : "Copy link"}</button>
          </div>
          {working && format === "clip" && <progress max={100} value={busy ?? 0} aria-label="Recording" />}
          <div role="status" className="small">
            {saved && <>Saved {saved.name} ({size(saved.size)}). {canSend && <button type="button" className="btn-sm primary" onClick={send}>Send to an app</button>}</>}
            {link === "manual" && <>Copy this link: <input className="share-link" readOnly value={address} aria-label="Link to this chart" onFocus={(e) => e.target.select()} /></>}
          </div>
          <p className="small muted">1080 × 1920. The top and bottom stay clear for the buttons YouTube and Instagram draw over your video.</p>
        </div>
      </div>
    </dialog>
  );
}
