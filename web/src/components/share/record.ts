const TYPES = [["video/mp4;codecs=avc1.640028", "mp4"], ["video/mp4;codecs=avc1.4D0028", "mp4"], ["video/mp4", "mp4"], ["video/webm;codecs=vp9", "webm"], ["video/webm", "webm"]] as const;

/** The best clip format this browser can record, MP4 first because Instagram takes nothing else. null = can't record. */
export function clipType(): { mime: string; ext: "mp4" | "webm" } | null {
  if (typeof MediaRecorder === "undefined" || !HTMLCanvasElement.prototype.captureStream) return null;
  const t = TYPES.find(([m]) => MediaRecorder.isTypeSupported(m));
  return t ? { mime: t[0], ext: t[1] } : null;
}

/** Plays `paint` on the canvas in real time and records it. Rejects if stopped or if the tab goes to the background, where browsers freeze animation. */
export function record(canvas: HTMLCanvasElement, paint: (t: number) => void, seconds: number, mime: string, onProgress: (p: number) => void, stop: AbortSignal): Promise<Blob> {
  return new Promise((resolve, reject) => {
    paint(0);
    const stream = canvas.captureStream(30), parts: Blob[] = [];
    let raf = 0, failed: Error | null = null;
    const finish = (e?: Error) => { failed ??= e ?? null; cancelAnimationFrame(raf); if (rec.state !== "inactive") rec.stop(); };
    const hidden = () => document.hidden && finish(new Error("Recording stopped because this tab went to the background. Keep it open for the six seconds."));
    const aborted = () => finish(new DOMException("Stopped", "AbortError"));
    const clean = () => { stream.getTracks().forEach((t) => t.stop()); document.removeEventListener("visibilitychange", hidden); stop.removeEventListener("abort", aborted); };
    let rec: MediaRecorder;
    try { rec = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 12_000_000 }); } catch (e) { stream.getTracks().forEach((t) => t.stop()); reject(e as Error); return; }
    rec.ondataavailable = (e) => e.data.size && parts.push(e.data);
    rec.onerror = () => finish(new Error("The browser stopped the recording."));
    rec.onstop = () => { clean(); if (failed) reject(failed); else if (!parts.length) reject(new Error("The recording came out empty.")); else resolve(new Blob(parts, { type: mime.split(";")[0] })); };
    document.addEventListener("visibilitychange", hidden);
    stop.addEventListener("abort", aborted);
    rec.start(500);
    let t0 = 0, shown = -1;
    const step = (now: number) => {
      t0 ||= now;
      const t = (now - t0) / 1000, p = Math.min(100, Math.round((t / seconds) * 20) * 5);
      paint(Math.min(t, seconds));
      if (p !== shown) onProgress(shown = p);
      if (t >= seconds) finish(); else raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
  });
}
