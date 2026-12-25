/** Vercel calls this every 15 minutes (vercel.json) to start the API again if Render has stopped it.
 *  Starting takes about a minute, hence the long wait. The free plan allows 5,000 runs a month; this uses about 3,000. */
export async function GET() {
  const api = process.env.VITE_API_URL?.replace(/\/+$/, "");
  if (!api) return Response.json({ error: "VITE_API_URL is not set" }, { status: 500 });
  const start = Date.now();
  try {
    const r = await fetch(`${api}/health`, { signal: AbortSignal.timeout(110_000), cache: "no-store" });
    return Response.json({ awake: r.ok, ms: Date.now() - start }, { status: r.ok ? 200 : 502 });
  } catch {
    return Response.json({ awake: false, ms: Date.now() - start }, { status: 502 });
  }
}
