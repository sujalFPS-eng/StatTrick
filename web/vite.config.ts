import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import seo, { siteUrl } from "./seo.ts";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, import.meta.dirname, ""), site = siteUrl(env);
  // as in vercel.json: the login cookie needs the site's own address
  const proxy = { "/session": { target: env.VITE_API_URL || "http://localhost:8000", changeOrigin: true, rewrite: (path: string) => `/game${path}` } };
  return {
    server: { proxy }, preview: { proxy },
    plugins: [react(), seo(site, env.VITE_API_URL)],
    define: { "import.meta.env.VITE_SITE_URL": JSON.stringify(site), "import.meta.env.VITE_ON_VERCEL": JSON.stringify(!!env.VERCEL) },
  };
});
