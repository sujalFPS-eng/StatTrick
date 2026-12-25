# StatTrick web

The new StatTrick front end (React + Vite + TypeScript, "Matchday" design). It reads everything from
the API in `../api`; it has no data of its own.

```bash
cp .env.example .env          # point VITE_API_URL at the API
npm install
npm run dev                   # http://localhost:5173
```

Run the API alongside it (`uvicorn api.main:app --port 8000` from the repo root); its default
`ALLOWED_ORIGINS` already allows the dev server.

## Deploy (Vercel, free)
New Project > import the repo > Root Directory `web` (Vite is detected). Set `VITE_API_URL` to the
Render API URL, then add the Vercel URL to the API's `ALLOWED_ORIGINS` on Render. `vercel.json`
sends every path to the app so links like `/player/Bukayo%20Saka` load directly.

`vercel.json` also sends `/data/*` to the API and keeps the answers in Vercel's cache: fresh for ten minutes, then served
at once for up to a day while a new one is fetched. **If the API's address changes, change it in `vercel.json` as well as in
`VITE_API_URL`.** Games and accounts are never cached; they call the API directly.

## Being found on Google
The build writes an HTML file with its own title, description and link preview for every page, club and player, plus
`sitemap.xml` and `robots.txt` (`seo.ts`). The words are in `src/lib/nav.ts`.

- **The address** sets itself: the build uses the project's domain on Vercel, so after adding a domain just redeploy.
  In Vercel, "Enable access to System Environment Variables" must be on. `SITE_URL` overrides it (needed on other hosts).
- **Deploy the API first.** The build asks it for the players and clubs. If it can't, the build still works but the
  site map has only the main pages; redeploy to fix it. New players join the site map at the next deploy.
- **Once live:** add the site in [Google Search Console](https://search.google.com/search-console) and submit `sitemap.xml`.

Charts are hand-written SVG components in `src/components/charts/` (all of them on one page at `/__charts`
in dev) and need no chart library.

## Making a video
**Stories** (`GET /stories`) lists football stories the data supports this week, each with its chart. **Share / video**
on any chart saves a vertical 1080x1920 picture or a six-second clip, with the hook, source and closing line
on it. The closing line can be edited, for example to carry the site's address.
