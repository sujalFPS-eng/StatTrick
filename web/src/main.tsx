import { lazy, StrictMode, Suspense, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./styles.css";
import Layout from "./components/Layout";
import { Skeleton } from "./components/Status";
import { startCounting } from "./lib/count";
import Home from "./pages/Home";
import NotFound from "./pages/NotFound";

// Each page is its own download, so the first visit only fetches the page it opens.
const Player = lazy(() => import("./pages/Player")), FindPlayer = lazy(() => import("./pages/Player").then((m) => ({ default: m.FindPlayer })));
const Replace = lazy(() => import("./pages/Replace")), Screener = lazy(() => import("./pages/Screener")), Compare = lazy(() => import("./pages/Compare")), Gaps = lazy(() => import("./pages/Gaps")), Team = lazy(() => import("./pages/Team")), Shortlist = lazy(() => import("./pages/Shortlist")), Methodology = lazy(() => import("./pages/Methodology")), BallonDor = lazy(() => import("./pages/BallonDor")), Studio = lazy(() => import("./pages/Studio")), News = lazy(() => import("./pages/News")), Stories = lazy(() => import("./pages/Stories"));
const Versus = lazy(() => import("./pages/Versus")), Match = lazy(() => import("./pages/Match"));
const Play = lazy(() => import("./pages/Play")), Curler = lazy(() => import("./pages/Curler")), HigherLower = lazy(() => import("./pages/HigherLower")), Google = lazy(() => import("./pages/Google")), About = lazy(() => import("./pages/About")), Privacy = lazy(() => import("./pages/Privacy")), Numbers = lazy(() => import("./pages/Numbers")), BackFour = lazy(() => import("./pages/BackFour")), CleanSheet = lazy(() => import("./pages/CleanSheet"));
const open = (page: ReactNode, what = "Loading the page") => <Suspense fallback={<Skeleton what={what} />}>{page}</Suspense>;
const game = (page: ReactNode) => open(page, "Loading the game");
// A tab left open across an update asks for page files that are gone: load the new version, once.
addEventListener("vite:preloadError", (e) => {
  const last = Number(sessionStorage.getItem("reloaded") ?? 0);
  if (Date.now() - last < 60_000) return;
  e.preventDefault();
  sessionStorage.setItem("reloaded", String(Date.now()));
  location.reload();
});
// every chart on one page, for building and testing; not in the production bundle
const Gallery = import.meta.env.DEV ? lazy(() => import("./pages/Gallery")) : null;

startCounting();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="player" element={open(<FindPlayer />)} />
          <Route path="player/:name" element={open(<Player />)} />
          <Route path="play" element={game(<Play />)} />
          <Route path="play/curler" element={game(<Curler />)} />
          <Route path="play/higher-or-lower" element={game(<HigherLower />)} />
          <Route path="play/back-four" element={game(<BackFour />)} />
          <Route path="play/clean-sheet" element={game(<CleanSheet />)} />
          <Route path="play/1v1" element={game(<Versus />)} />
          <Route path="play/1v1/:id" element={game(<Match />)} />
          <Route path="play/google" element={open(<Google />, "Signing you in")} />
          <Route path="about" element={open(<About />)} />
          <Route path="privacy" element={open(<Privacy />)} />
          <Route path="numbers" element={open(<Numbers />)} />
          <Route path="replace" element={open(<Replace />)} />
          <Route path="screener" element={open(<Screener />)} />
          <Route path="compare" element={open(<Compare />)} />
          <Route path="gaps" element={open(<Gaps />)} />
          <Route path="team" element={open(<Team />)} />
          <Route path="team/:club" element={open(<Team />)} />
          <Route path="shortlist" element={open(<Shortlist />)} />
          <Route path="methodology" element={open(<Methodology />)} />
          <Route path="ballon-dor" element={open(<BallonDor />)} />
          <Route path="studio" element={open(<Studio />)} />
          <Route path="stories" element={open(<Stories />)} />
          {Gallery && <Route path="__charts" element={<Suspense><Gallery /></Suspense>} />}
          <Route path="news" element={open(<News />)} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
