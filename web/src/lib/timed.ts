/** fetch that gives up, so a page never loads for ever. The API needs about a minute to start if it was stopped. */
export const START_MS = 75_000, CACHED_MS = 25_000;
export async function fetchFor(ms: number, u: string, init: RequestInit = {}): Promise<Response> {
  const stop = new AbortController(), outer = init.signal, pass = () => stop.abort();
  const id = setTimeout(pass, ms);
  if (outer?.aborted) pass(); else outer?.addEventListener("abort", pass);
  try {
    const r = await fetch(u, { ...init, signal: stop.signal });
    const body = await r.arrayBuffer();                       // the answer itself may stall too, so it falls under the same limit
    return new Response([204, 205, 304].includes(r.status) ? null : body, { status: r.status, statusText: r.statusText, headers: r.headers });
  } catch (e) {
    if (stop.signal.aborted && !outer?.aborted) throw new Error("Network timeout");          // <ErrorBox> has the words for it
    throw e;
  } finally { clearTimeout(id); outer?.removeEventListener("abort", pass); }
}
