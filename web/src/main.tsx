import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "./styles.css";
import Layout from "./components/Layout";
import { Skeleton } from "./components/Status";
import Player, { DefaultPlayer } from "./pages/Player";
import Replace from "./pages/Replace";
import Screener from "./pages/Screener";
import Compare from "./pages/Compare";
import Gaps from "./pages/Gaps";
import Team from "./pages/Team";
import Shortlist from "./pages/Shortlist";
import Methodology from "./pages/Methodology";
import BallonDor from "./pages/BallonDor";
import Studio from "./pages/Studio";
import News from "./pages/News";
import Stories from "./pages/Stories";

const Play = lazy(() => import("./pages/Play"));
// every chart on one page, for building and testing; not in the production bundle
const Gallery = import.meta.env.DEV ? lazy(() => import("./pages/Gallery")) : null;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Navigate to="/player" replace />} />
          <Route path="player" element={<DefaultPlayer />} />
          <Route path="player/:name" element={<Player />} />
          <Route path="play" element={<Suspense fallback={<Skeleton what="Loading the puzzle" />}><Play /></Suspense>} />
          <Route path="replace" element={<Replace />} />
          <Route path="screener" element={<Screener />} />
          <Route path="compare" element={<Compare />} />
          <Route path="gaps" element={<Gaps />} />
          <Route path="team" element={<Team />} />
          <Route path="team/:club" element={<Team />} />
          <Route path="shortlist" element={<Shortlist />} />
          <Route path="methodology" element={<Methodology />} />
          <Route path="ballon-dor" element={<BallonDor />} />
          <Route path="studio" element={<Studio />} />
          <Route path="stories" element={<Stories />} />
          {Gallery && <Route path="__charts" element={<Suspense><Gallery /></Suspense>} />}
          <Route path="news" element={<News />} />
          <Route path="*" element={<div className="state">Page not found.</div>} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
