/** What search engines and link previews read. The app is one page drawn by JavaScript, so the build writes a small
 *  HTML file per address with its own title, description and link preview, plus sitemap.xml and robots.txt.
 *  The words come from src/lib/nav.ts. An address without a file gets app.html (vercel.json) and the app fills it in. */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import type { Plugin } from "vite";
import { CHALLENGE, GAMES, PLACES, pageInfo, type PageInfo } from "./src/lib/nav.ts";

const ACCOUNTS = ["https://www.instagram.com/stattrick.footy/", "https://x.com/stattrickfooty", "https://www.youtube.com/channel/UC19xSkQC7lY0thwnmHqA9YA", "https://www.tiktok.com/@stattrick.footy"];
const MARK = "<!--page-->";
const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

export interface Names { players: string[]; clubs: string[] }

/** The site's own address: SITE_URL if set, else the domain Vercel gives the project, else none yet. */
export function siteUrl(env: Record<string, string | undefined>) {
  const at = (env.SITE_URL || env.VERCEL_PROJECT_PRODUCTION_URL || "").trim().replace(/\/+$/, "");
  return !at || /^https?:\/\//.test(at) ? at : `https://${at}`;
}

/** The picture under a shared link: a player's own (api/preview.js), or the one for the whole site. */
const picture = (page: PageInfo, site: string) => {
  const [, player] = /^\/player\/([^/]+)$/.exec(page.path) ?? [];
  return player ? { src: `${site}/api/preview?player=${player}`, alt: page.title } : { src: `${site}/link-preview.png`, alt: "StatTrick: football, explained by numbers" };
};

/** The part of <head> that differs per page. `own` is false for app.html, which stands in for many addresses and so must not name one. */
export function head(page: PageInfo, site: string, own = true) {
  const tags = [
    `<title>${esc(page.title)}</title>`,
    `<meta name="description" content="${esc(page.about)}" />`,
    `<meta property="og:site_name" content="StatTrick" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:title" content="${esc(page.title)}" />`,
    `<meta property="og:description" content="${esc(page.about)}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:site" content="@stattrickfooty" />`,
  ];
  if (site) tags.push(`<meta property="og:image" content="${esc(picture(page, site).src)}" />`, `<meta property="og:image:width" content="1200" />`, `<meta property="og:image:height" content="630" />`, `<meta property="og:image:alt" content="${esc(picture(page, site).alt)}" />`);
  if (site && own) tags.push(`<link rel="canonical" href="${esc(site + page.path)}" />`, `<meta property="og:url" content="${esc(site + page.path)}" />`);
  if (site && own && page.path === "/") tags.push(`<script type="application/ld+json">${JSON.stringify({
    "@context": "https://schema.org",
    "@graph": [
      { "@type": "WebSite", name: "StatTrick", alternateName: ["StatTrick Footy", "StatTrick Soccer"], url: `${site}/` },
      { "@type": "Organization", name: "StatTrick", url: `${site}/`, logo: `${site}/logo.png`, sameAs: ACCOUNTS },
    ],
  }).replace(/</g, "\\u003c")}</script>`);
  return tags.join("\n    ");
}

/** What the page may load and talk to: its own files, Google's fonts and our API. Should someone else's script ever get
 *  onto a page, it can't run or send a login anywhere. Only in the build: the dev server needs inline scripts. */
export function policy(api: string | undefined) {
  const at = api || "http://localhost:8000";
  if (!URL.canParse(at)) throw new Error(`VITE_API_URL must be a full address such as https://stattrick-api.onrender.com, not "${at}"`);
  const rules = ["default-src 'self'", "script-src 'self'", "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com", "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob:", "media-src 'self' blob:", `connect-src 'self' ${new URL(at).origin}`, "object-src 'none'", "base-uri 'none'", "form-action 'self'"];
  return `<meta http-equiv="Content-Security-Policy" content="${rules.join("; ")}" />`;
}

/** Every page worth finding in a search. /team only forwards to a club, and each club is listed itself. */
export function pages({ players, clubs }: Names): PageInfo[] {
  const at = (kind: string) => (name: string) => `/${kind}/${encodeURIComponent(name)}`;
  return ["/", ...[...Object.values(PLACES), ...Object.values(GAMES)].map((p) => p.to).filter((to) => to !== PLACES.team.to), ...clubs.map(at("team")), ...players.map(at("player"))]
    .map(pageInfo).filter((p) => !p.hidden);
}

export const sitemap = (list: PageInfo[], site: string) =>
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${list.map((p) => `<url><loc>${esc(site + p.path)}</loc></url>`).join("\n")}\n</urlset>\n`;

export const robots = (site: string) => `User-agent: *\nAllow: /\n${site ? `\nSitemap: ${site}/sitemap.xml\n` : ""}`;

/** Every player and club the API knows. A sleeping API can take a minute to answer, hence the long wait and second try. */
async function names(api: string | undefined, warn: (s: string) => void): Promise<Names> {
  if (api) for (let left = 2; left; left--) try {
    const r = await fetch(`${api.replace(/\/+$/, "")}/names`, { signal: AbortSignal.timeout(100_000) });
    if (r.ok) return await r.json() as Names;
    throw new Error(`HTTP ${r.status}`);
  } catch (e) { warn(`Couldn't get the player list from ${api}: ${e instanceof Error ? e.message : e}`); }
  warn("The site map has no player or club pages this time. Set VITE_API_URL to a running API and build again.");
  return { players: [], clubs: [] };
}

export default function seo(site: string, api?: string): Plugin {
  let out = "dist", building = false;
  return {
    name: "stattrick-seo",
    configResolved(c) { out = join(c.root, c.build.outDir); building = c.command === "build"; },
    transformIndexHtml: (html) => (building ? html : html.replace(MARK, () => head(pageInfo("/"), site))),
    async closeBundle() {
      if (!building) return;
      const html = readFileSync(join(out, "index.html"), "utf8");
      if (!html.includes(MARK)) throw new Error(`index.html has lost its ${MARK} line`);
      const csp = policy(api);
      const write = (file: string, page: PageInfo, own = true) => {
        mkdirSync(dirname(join(out, file)), { recursive: true });
        writeFileSync(join(out, file), html.replace(MARK, () => `${csp}\n    ${head(page, site, own)}`));
      };
      const list = pages(await names(api, (s) => this.warn(s)));
      write("app.html", pageInfo("/"), false);
      write("challenge.html", { path: "/", ...CHALLENGE }, false);                 // every match has its own address; vercel.json sends them here
      for (const p of list) {
        const file = decodeURIComponent(p.path);
        // a name with a slash in it can't be a file; app.html serves it
        if (file.split("/").length === p.path.split("/").length) write(join(file, "index.html"), p);
      }
      writeFileSync(join(out, "robots.txt"), robots(site));
      if (site) writeFileSync(join(out, "sitemap.xml"), sitemap(list, site));
      else this.warn("No SITE_URL, so no site map. That is fine until the site has an address.");
      this.info(`${list.length} pages for search engines${site ? ` at ${site}` : ""}`);
    },
  };
}
