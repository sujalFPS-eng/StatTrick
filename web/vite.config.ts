import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import seo, { siteUrl } from "./seo.ts";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, import.meta.dirname, ""), site = siteUrl(env);
  return {
    plugins: [react(), seo(site, env.VITE_API_URL)],
    define: { "import.meta.env.VITE_SITE_URL": JSON.stringify(site), "import.meta.env.VITE_ON_VERCEL": JSON.stringify(!!env.VERCEL) },
  };
});
