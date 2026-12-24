import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { ChartThemeContext, LIGHT, NIGHT } from "../charts";
import { clamp } from "../charts/geometry";
import { compile, type Draw } from "./paint";
import type { ShareSpec } from "./types";

export const W = 1080, H = 1920;
/** Shorts and Reels cover the top 220 px, the bottom 340 px and a strip on the right with their own buttons. */
const TOP = 220, BOTTOM = H - 340, SIDE = 96, INNER = W - 2 * SIDE;
export const SECONDS = 6;
const GROW = [0.4, 2.3], END_IN = 3.3, STEPS = 48;
const DISPLAY = '"Space Grotesk", Inter, system-ui, sans-serif', BODY = "Inter, system-ui, sans-serif";

export type Theme = "light" | "night";
const LOOK = {
  light: { chart: LIGHT, page: LIGHT.surface, head: "#2448E0", hook: "#FFFFFF", num: "#FFC08F", brand: "#FFFFFF", foot: "#FF7A1A", footText: "#0E1424" },
  night: { chart: NIGHT, page: NIGHT.surface, head: "#0E1424", hook: "#FFFFFF", num: "#FF9A4D", brand: "#C3CADB", foot: "#2448E0", footText: "#FFFFFF" },
};

/** Loads the faces the frame draws with, including the subset that holds this text's accents. False if one didn't arrive. */
async function loadFonts(text: string): Promise<boolean> {
  const want = [`700 80px "Space Grotesk"`, ...[400, 500, 600, 700].map((w) => `${w} 28px Inter`)];
  try {
    const got = await Promise.race([Promise.all(want.map((f) => document.fonts.load(f, text))), new Promise<null>((r) => setTimeout(() => r(null), 5000))]);
    return !!got && got.every((f) => f.length > 0);
  } catch { return false; }
}

/** Greedy lines, then narrowed as far as the line count allows so the last line isn't one lonely word. */
function wrap(c: CanvasRenderingContext2D, text: string, max: number): string[] {
  const fill = (width: number) => text.split("\n").flatMap((para) => {
    const out: string[] = [];
    for (const word of para.split(/\s+/).filter(Boolean)) {
      const last = out[out.length - 1];
      if (last !== undefined && c.measureText(`${last} ${word}`).width <= width) out[out.length - 1] = `${last} ${word}`;
      else out.push(word);
    }
    return out;
  });
  const lines = fill(max);
  for (let w = max - 20; w > max * 0.6; w -= 20) {
    const tighter = fill(w);
    if (tighter.length > lines.length || tighter.some((l) => c.measureText(l).width > w)) break;
    lines.splice(0, lines.length, ...tighter);
  }
  return lines;
}

interface Hook { lines: string[]; size: number; cut: boolean }
function fitHook(c: CanvasRenderingContext2D, text: string): Hook {
  let lines: string[] = [], size = 90;
  for (; size >= 52; size -= 4) {
    c.font = `700 ${size}px ${DISPLAY}`;
    lines = wrap(c, text, INNER);
    if (lines.length * size * 1.08 <= 296 && lines.every((l) => c.measureText(l).width <= INNER)) return { lines, size, cut: false };
  }
  const keep = lines.slice(0, 6);
  if (lines.length > 6) keep[5] = `${keep[5].replace(/[\s.,]+$/, "")}…`;
  return { lines: keep, size: 52, cut: true };
}

const NUMBER = /((?<![\w-]|per )[−+]?(?!(?:19|20)\d\d\b)€?\d[\d.,]*(?:%|(?:[MBK]|st|nd|rd|th)\b)?)/;          // the figures a viewer should catch: not years, not "under-23", not "per 90"
function drawHook(c: CanvasRenderingContext2D, h: Hook, y: number, color: string, accent: string) {
  c.font = `700 ${h.size}px ${DISPLAY}`; c.textAlign = "left";
  h.lines.forEach((l, i) => {
    let x = SIDE;
    l.split(NUMBER).forEach((part, k) => {
      const trail = k % 2 ? part.match(/[.,]+$/)?.[0] ?? "" : "", main = part.slice(0, part.length - trail.length);
      c.fillStyle = k % 2 ? accent : color; c.fillText(main, x, y + (i + 0.8) * h.size * 1.08); x += c.measureText(main).width;
      if (trail) { c.fillStyle = color; c.fillText(trail, x, y + (i + 0.8) * h.size * 1.08); x += c.measureText(trail).width; }
    });
  });
}

const tick = () => new Promise<void>((r) => setTimeout(r));                         // out of React's effect, and lets the dialog breathe
const out3 = (p: number) => 1 - (1 - clamp(p, 0, 1)) ** 3;
function pitch(c: CanvasRenderingContext2D, color: string, draw: (c: CanvasRenderingContext2D) => void) {
  c.save(); c.globalAlpha = 0.14; c.strokeStyle = color; c.lineWidth = 6; c.setLineDash([]); c.beginPath(); draw(c); c.stroke(); c.restore();
}

export interface Scene { paint: (c: CanvasRenderingContext2D, t: number) => void; animate: (alive: () => boolean) => Promise<void>; fonts: boolean; hookCut: boolean; label: string }
export interface SceneInput { spec: ShareSpec; hook: string; endLine: string; theme: Theme }

/** Renders the chart off screen at export size and returns a painter for any moment of the clip. t = SECONDS is the still. */
export function chartHost() {
  const el = document.createElement("div");
  el.setAttribute("aria-hidden", "true");
  el.style.cssText = `position:fixed;left:-20000px;top:0;width:${W}px;visibility:hidden`;
  document.body.append(el);
  const root = createRoot(el);
  return {
    async scene({ spec, hook, endLine, theme }: SceneInput): Promise<Scene> {
      await tick();
      const look = LOOK[theme], c = document.createElement("canvas").getContext("2d")!;
      const draft = spec.render({ width: INNER, height: 700, fontScale: 2.4, progress: 1 });
      flushSync(() => root.render(<ChartThemeContext value={look.chart}>{draft}</ChartThemeContext>));                     // only to learn which letters the chart needs
      const fonts = await loadFonts(`${hook}${endLine}${spec.source}${el.textContent}Aa0`);
      const h = fitHook(c, hook.trim() || " "), hookY = TOP + 66, headEnd = hookY + h.lines.length * h.size * 1.08 + 44;
      c.font = `500 28px ${BODY}`;
      const src = wrap(c, spec.source, INNER).slice(0, 2);
      const footY = BOTTOM - 116, srcY = footY - 34 - src.length * 38 - (spec.asOf ? 40 : 0);
      const box = { y: headEnd + 40, h: srcY - 24 - (headEnd + 40) };
      let label = "";
      const shot = (progress: number): Draw => {
        const node = spec.render({ width: INNER, height: box.h, fontScale: 2.4, progress });
        flushSync(() => root.render(<ChartThemeContext value={look.chart}>{node}</ChartThemeContext>));
        const svgs = [...el.querySelectorAll("svg")];
        if (!svgs.length) throw new Error("This chart has too little data to export.");
        label = svgs[0].getAttribute("aria-label") ?? "";
        const parts = svgs.map(compile), w = Math.max(...parts.map((p) => p.w)), tall = parts.reduce((a, p) => a + p.h, 0), k = Math.min(1, INNER / w, box.h / tall);
        return (g) => {
          g.save();
          g.translate(SIDE + (INNER - w * k) / 2, box.y + (box.h - tall * k) / 2); g.scale(k, k);
          for (const p of parts) { p.draw(g); g.translate(0, p.h); }
          g.restore();
        };
      };
      const last = shot(1);
      let frames: Draw[] = [];
      let end = endLine.trim(), endSize = 54;
      for (; endSize > 34; endSize -= 2) { c.font = `700 ${endSize}px ${DISPLAY}`; if (c.measureText(end).width <= INNER) break; }
      while (end.length > 1 && c.measureText(end).width > INNER) end = `${end.slice(0, -2)}…`;
      return {
        fonts, hookCut: h.cut, label,
        async animate(alive) {
          const made: Draw[] = [];
          await tick();
          for (let i = 0; i < STEPS && alive(); i++) {
            made.push(shot(out3(i / STEPS)));
            if (i % 4 === 3) await tick();
          }
          if (alive()) frames = [...made, last];
        },
        paint(g, t) {
          g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.textBaseline = "alphabetic";
          g.fillStyle = look.page; g.fillRect(0, 0, W, H);
          g.fillStyle = look.head; g.fillRect(0, 0, W, headEnd);
          g.save(); g.beginPath(); g.rect(0, 0, W, headEnd); g.clip();
          pitch(g, "#FFFFFF", (p) => { p.arc(W - 40, 200, 300, 0, 7); p.moveTo(W - 40, 0); p.lineTo(W - 40, H); });
          g.restore();
          if (theme === "night") { g.fillStyle = "#FF7A1A"; g.fillRect(SIDE, headEnd - 12, 120, 8); }
          g.fillStyle = look.brand; g.font = `700 36px ${DISPLAY}`; g.textAlign = "left"; g.fillText("stattrick", SIDE, TOP + 32);
          drawHook(g, h, hookY, look.hook, look.num);
          const p = (t - GROW[0]) / (GROW[1] - GROW[0]);
          (frames.length ? frames[Math.round(clamp(p, 0, 1) * STEPS)] : last)(g);
          let y = srcY + 28;
          g.textAlign = "left";
          if (spec.asOf) { g.font = `600 30px ${BODY}`; g.fillStyle = look.chart.ink; g.fillText(spec.asOf, SIDE, y); y += 40; }
          g.font = `500 28px ${BODY}`; g.fillStyle = look.chart.ink2;
          src.forEach((l, i) => g.fillText(l, SIDE, y + i * 38));
          const drop = (1 - out3((t - END_IN) / 0.5)) * (H - footY);
          g.save(); g.translate(0, drop);
          g.fillStyle = look.foot; g.fillRect(0, footY, W, H - footY);
          g.save(); g.beginPath(); g.rect(0, footY, W, H - footY); g.clip();
          pitch(g, look.footText, (q) => { q.rect(W / 2 - 330, H - 230, 660, 400); q.rect(W / 2 - 150, H - 90, 300, 200); q.moveTo(W / 2 + 118, H - 230); q.arc(W / 2, H - 170, 132, -0.47, Math.PI + 0.47, true); });
          g.restore();
          g.fillStyle = look.footText; g.font = `700 ${endSize}px ${DISPLAY}`; g.textAlign = "center"; g.fillText(end, W / 2, footY + 76);
          g.restore();
        },
      };
    },
    close() { setTimeout(() => root.unmount()); el.remove(); },                 // React refuses to unmount a root while it renders
  };
}
