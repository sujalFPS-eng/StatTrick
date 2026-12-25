/** The picture a chat or an app shows under a link to a player: /api/preview?player=Pedri (web/seo.ts puts it in the page).
 *  Vercel keeps each one for a day, so the free plan's functions run about once per player and day.
 *  Whatever goes wrong, the picture for the whole site is shown instead. */
import { readFileSync } from "node:fs";
import { ImageResponse } from "@vercel/og";

const font = (file) => readFileSync(new URL(`./_fonts/${file}.woff`, import.meta.url));
const FONTS = [["Space Grotesk", 700, "space-grotesk-latin-700"], ["Space Grotesk", 700, "space-grotesk-latin-ext-700"], ["Inter", 600, "inter-latin-600"], ["Inter", 600, "inter-latin-ext-600"]]
  .map(([name, weight, file]) => ({ name, weight, style: "normal", data: font(file) }));
const POSITION = { GK: "Goalkeeper", CB: "Centre-back", FULLBACK: "Full-back", CDM: "Defensive midfielder", CM: "Central midfielder", CAM: "Attacking midfielder", WINGER: "Winger", ST: "Striker" };
const DISPLAY = { fontFamily: "Space Grotesk", fontWeight: 700 };

const box = (style, ...children) => ({ type: "div", props: { style: { display: "flex", ...style }, children } });
const euros = (m) => (m >= 10 ? `€${Math.round(m)}M` : m >= 1 ? `€${m.toFixed(1)}M` : `€${Math.round(m * 1000)}K`);
const many = (n, word) => (n === 1 ? word.replace(/s$/, "") : word);

/** What to say about a player: up to four big numbers. */
export function facts({ profile: p, this_season: s }) {
  const season = !s ? [] : p.pos_clean === "GK" ? [[s.games, many(s.games, "games")], [s.clean_sheets, many(s.clean_sheets, "clean sheets")]] : [[s.games, many(s.games, "games")], [s.goals, many(s.goals, "goals")], [s.assists, many(s.assists, "assists")]];
  return [...season.filter(([n]) => n != null).map(([n, word]) => [String(n), word]), ...(p.actual_value_m ? [[euros(p.actual_value_m), "market price"]] : [])];
}

export function draw(detail) {
  const p = detail.profile, numbers = facts(detail), size = p.player.length > 24 ? 76 : p.player.length > 15 ? 96 : 116;
  return box({ width: 1200, height: 630, boxSizing: "border-box", background: "#2448E0", color: "#FFFFFF", flexDirection: "column", padding: "56px 64px", fontFamily: "Inter", fontWeight: 600 },
    box({ justifyContent: "space-between", fontSize: 30 }, box({ ...DISPLAY, fontSize: 36 }, "stattrick"), box({ color: "#D5DDFF" }, [POSITION[p.pos_clean], p.squad].filter(Boolean).join(", "))),
    box({ ...DISPLAY, fontSize: size, lineHeight: 1, letterSpacing: "-0.03em", marginTop: 44, maxWidth: 1072 }, p.player),
    box({ marginTop: "auto", flexDirection: "column" },
      ...(detail.this_season ? [box({ fontSize: 26, color: "#D5DDFF", marginBottom: 14 }, p.actual_value_m ? "This season in the league, and today's price" : "This season in the league")] : []),
      box({ gap: 56 }, ...numbers.map(([n, word]) => box({ flexDirection: "column" }, box({ ...DISPLAY, fontSize: 84, lineHeight: 1, color: "#FFC08F" }, n), box({ fontSize: 28, marginTop: 8 }, word))))),
    box({ marginTop: 38, fontSize: 28 }, "See strengths, price and similar players at stattrick.vercel.app"));
}

export async function GET(request) {
  const { searchParams, origin } = new URL(request.url), name = searchParams.get("player") ?? "", api = process.env.VITE_API_URL?.replace(/\/+$/, "");
  const standard = (seconds) => new Response(null, { status: 302, headers: { Location: `${origin}/link-preview.png`, "Cache-Control": `public, max-age=0, s-maxage=${seconds}` } });
  if (!api || !name || name.length > 80) return standard(86_400);
  try {
    const r = await fetch(`${api}/players/${encodeURIComponent(name)}`, { signal: AbortSignal.timeout(12_000) });
    if (!r.ok) return standard(r.status === 404 ? 86_400 : 60);
    const png = await new ImageResponse(draw(await r.json()), { width: 1200, height: 630, fonts: FONTS }).arrayBuffer();
    return new Response(png, { headers: { "Content-Type": "image/png", "Cache-Control": "public, max-age=3600, s-maxage=86400, stale-while-revalidate=604800" } });
  } catch {
    return standard(60);
  }
}
