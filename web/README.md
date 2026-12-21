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

Charts are small hand-written SVG components (`src/components/charts.tsx`) instead of Plotly,
so the whole app is about 95 KB gzipped.
