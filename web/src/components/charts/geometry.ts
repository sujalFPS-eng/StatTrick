/* Pure chart maths: no React, no DOM. The screen charts and the video export share it. */

/** Round ticks that enclose [min, max]: steps of 1, 2, 2.5 or 5 × 10^k, at most n + 1 of them. */
export function niceTicks(min: number, max: number, n = 5): number[] {
  if (!(max > min)) { max = min + (Math.abs(min) || 1); }
  const raw = (max - min) / n, mag = 10 ** Math.floor(Math.log10(raw));
  for (const m of [1, 2, 2.5, 5, 10, 20, 25, 50]) {
    const step = m * mag, lo = Math.floor(min / step + 1e-9), hi = Math.ceil(max / step - 1e-9);
    if (hi - lo <= n) return Array.from({ length: hi - lo + 1 }, (_, i) => +((lo + i) * step).toPrecision(12));
  }
  return [min, max];
}

/** 1, 2, 5, 10, 20… enclosing [min, max]; both must be above 0. */
export function logTicks(min: number, max: number): number[] {
  const all: number[] = [];
  for (let k = Math.floor(Math.log10(min)); k <= Math.ceil(Math.log10(max)); k++) for (const m of [1, 2, 5]) all.push(+(m * 10 ** k).toPrecision(6));
  const lo = all.filter((v) => v <= min * 1.0001).pop() ?? all[0], hi = all.find((v) => v >= max * 0.9999) ?? all[all.length - 1];
  return all.filter((v) => v >= lo && v <= hi);
}

export const linear = (d0: number, d1: number, r0: number, r1: number) => (v: number) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0);
export const logScale = (d0: number, d1: number, r0: number, r1: number) => {
  const f = linear(Math.log(d0), Math.log(d1), r0, r1);
  return (v: number) => f(Math.log(Math.max(v, d0)));
};
export const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
export const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b), m = s.length >> 1;
  return s.length ? (s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2) : 0;
};

let ctx: CanvasRenderingContext2D | null | undefined;
const FONT = "Inter, system-ui, sans-serif";
/** Text width in px. Measured on a canvas in the browser, estimated elsewhere. */
export function textWidth(s: string, size = 12, weight = 400): number {
  if (ctx === undefined) ctx = typeof document === "undefined" ? null : document.createElement("canvas").getContext("2d");
  if (!ctx) return s.length * size * 0.56;
  ctx.font = `${weight} ${size}px ${FONT}`;
  return ctx.measureText(s).width;
}

/** Shorten to fit, with an ellipsis. */
export function fitText(s: string, max: number, size = 12, weight = 400): string {
  if (textWidth(s, size, weight) <= max) return s;
  let t = s;
  while (t.length > 1 && textWidth(`${t}…`, size, weight) > max) t = t.slice(0, -1).trimEnd();
  return `${t}…`;
}

/** Break into at most `lines` lines no wider than max, at spaces and after hyphens. */
export function wrapText(s: string, max: number, size = 12, weight = 400, lines = 2): string[] {
  const words = s.split(/(?<=-)|\s+/).filter(Boolean), out: string[] = [];
  for (const w of words) {
    const last = out[out.length - 1], joined = last === undefined ? w : last.endsWith("-") ? last + w : `${last} ${w}`;
    if (last !== undefined && (textWidth(joined, size, weight) <= max || out.length === lines)) out[out.length - 1] = joined;
    else out.push(w);
  }
  return out.map((l) => fitText(l, max, size, weight));
}

const PARTICLES = new Set(["van", "von", "de", "der", "den", "di", "da", "del", "della", "dos", "do", "el", "la", "le", "ter", "ten", "mac", "al"]);
const SUFFIXES = new Set(["júnior", "junior", "jr", "jr.", "neto", "filho"]);
/** Players nobody calls by their last word. João Pedro, Igor Thiago and the like go by both. */
const CALLED: Record<string, string> = { "Estêvão Willian": "Estêvão", "João Pedro": "João Pedro", "Igor Thiago": "Igor Thiago", "Luis Henrique": "Luis Henrique", "Luiz Henrique": "Luiz Henrique", "Juan Jesus": "Juan Jesus" };
/** "Virgil van Dijk" -> "van Dijk", "Vinicius Júnior" -> "Vinicius Júnior", "Lee Kang-in" -> "Lee", "Pedri" -> "Pedri". */
export function surname(name: string): string {
  const w = name.replace(/ \(.+\)$/, "").trim().split(/\s+/), known = CALLED[w.join(" ")];
  if (known) return known;
  if (w.length === 2 && /^\p{Lu}\p{Ll}+-\p{Ll}+$/u.test(w[1])) return w[0];          // Korean names put the family name first: Kim Min-jae
  let i = w.length - 1;
  if (i > 0 && SUFFIXES.has(w[i].toLowerCase())) i--;
  while (i > 1 && PARTICLES.has(w[i - 1].toLowerCase())) i--;
  return w.slice(Math.max(i, 0)).join(" ");
}
/** Full name if it fits, else surname, else shortened surname. */
export const fitName = (name: string, max: number, size = 12, weight = 400) =>
  (textWidth(name, size, weight) <= max ? name : fitText(surname(name), max, size, weight));

export interface Box { x: number; y: number; w: number; h: number }
const hits = (a: Box, b: Box, pad = 0) => a.x < b.x + b.w + pad && b.x < a.x + a.w + pad && a.y < b.y + b.h + pad && b.y < a.y + a.h + pad;

export interface LabelItem { x: number; y: number; r: number; text?: string; must?: boolean }
export interface PlacedLabel { i: number; text: string; x: number; y: number; anchor: "start" | "middle" | "end" }
/**
 * Place labels beside their marks without hitting another label or mark. `items` come in priority order;
 * ones without text are only obstacles. A label with no free spot is dropped, unless `must`: then it may
 * cover marks (never another label) in the spot that covers fewest.
 */
export function placeLabels(items: LabelItem[], bounds: Box, size = 12, weight = 600, avoid: Box[] = []): PlacedLabel[] {
  const marks = items.map((m) => ({ x: m.x - m.r, y: m.y - m.r, w: 2 * m.r, h: 2 * m.r }));
  const taken: Box[] = [...avoid], out: PlacedLabel[] = [];
  items.forEach((m, i) => {
    if (!m.text) return;
    const w = textWidth(m.text, size, weight), h = size * 1.2, g = m.r + 5;
    const spots: [number, number, PlacedLabel["anchor"]][] = [
      [m.x + g, m.y, "start"], [m.x - g, m.y, "end"], [m.x, m.y - g - h / 2, "middle"], [m.x, m.y + g + h / 2, "middle"],
      [m.x + g * 0.7, m.y - g - 2, "start"], [m.x + g * 0.7, m.y + g + 2, "start"], [m.x - g * 0.7, m.y - g - 2, "end"], [m.x - g * 0.7, m.y + g + 2, "end"],
      [m.x - m.r, m.y - g - h / 2, "start"], [m.x - m.r, m.y + g + h / 2, "start"]];
    let best: { box: Box; n: number; s: (typeof spots)[number] } | null = null;
    for (const s of spots) {
      const box = { x: s[2] === "start" ? s[0] : s[2] === "end" ? s[0] - w : s[0] - w / 2, y: s[1] - h / 2, w, h };
      if (box.x < bounds.x || box.y < bounds.y || box.x + w > bounds.x + bounds.w || box.y + h > bounds.y + bounds.h) continue;
      if (taken.some((t) => hits(t, box, 3))) continue;
      const n = marks.reduce((k, b, j) => k + (j !== i && hits(b, box) ? 1 : 0), 0);
      if (!best || n < best.n) best = { box, n, s };
      if (n === 0) break;
    }
    if (!best || (best.n > 0 && !m.must)) return;
    taken.push(best.box);
    out.push({ i, text: m.text, x: best.s[0], y: best.s[1], anchor: best.s[2] });
  });
  return out;
}

/** Vertical offsets that keep equal dots from overlapping: in x order, each takes the free spot nearest the middle. */
export function packSwarm(xs: number[], r: number | number[], gap = 1): number[] {
  const R = (i: number) => (typeof r === "number" ? r : r[i]);
  const order = xs.map((_, i) => i).sort((a, b) => xs[a] - xs[b] || a - b), out = new Array<number>(xs.length).fill(0), placed: number[] = [];
  const maxR = typeof r === "number" ? r : Math.max(0, ...r);
  for (const i of order) {
    const near = placed.filter((j) => xs[i] - xs[j] < R(i) + maxR + gap);
    const clear = (y: number) => near.every((j) => (xs[i] - xs[j]) ** 2 + (y - out[j]) ** 2 >= (R(i) + R(j) + gap) ** 2 - 1e-6);
    const spots = [0, ...near.flatMap((j) => {
      const d = Math.sqrt(Math.max(0, (R(i) + R(j) + gap) ** 2 - (xs[i] - xs[j]) ** 2));
      return [out[j] + d, out[j] - d];
    })].sort((a, b) => Math.abs(a) - Math.abs(b) || a - b);
    out[i] = spots.find(clear) ?? 0;
    placed.push(i);
  }
  return out;
}

/** Squarified treemap: boxes for `values` (largest first works best) filling `area`. */
export function squarify(values: number[], area: Box): Box[] {
  const total = values.reduce((a, b) => a + b, 0), out: Box[] = [];
  if (!(total > 0) || area.w <= 0 || area.h <= 0) return values.map(() => ({ x: area.x, y: area.y, w: 0, h: 0 }));
  const k = (area.w * area.h) / total;
  let { x, y, w, h } = area, i = 0;
  const worst = (row: number[], side: number) => {
    const s = row.reduce((a, b) => a + b, 0), t = s / side;
    return Math.max(...row.map((v) => Math.max(t / (v / t), v / t / t)));
  };
  while (i < values.length) {
    const side = Math.max(1e-6, Math.min(w, h)), row = [Math.max(values[i] * k, 1e-6)];
    while (i + row.length < values.length) {
      const next = Math.max(values[i + row.length] * k, 1e-6);
      if (worst([...row, next], side) > worst(row, side)) break;
      row.push(next);
    }
    const thick = row.reduce((a, b) => a + b, 0) / side;
    let at = 0;
    for (const v of row) {
      const len = v / thick;
      out.push(w >= h ? { x, y: y + at, w: thick, h: len } : { x: x + at, y, w: len, h: thick });
      at += len;
    }
    if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; }
    i += row.length;
  }
  return out;
}

export const polar = (cx: number, cy: number, r: number, a: number): [number, number] => [cx + Math.cos(a) * r, cy + Math.sin(a) * r];
/** Ring segment from angle a0 to a1 (radians, clockwise from 3 o'clock). */
export function arcPath(cx: number, cy: number, r0: number, r1: number, a0: number, a1: number): string {
  const big = a1 - a0 > Math.PI ? 1 : 0, p = (r: number, a: number) => polar(cx, cy, r, a).map((v) => v.toFixed(2)).join(",");
  return `M${p(r1, a0)}A${r1},${r1} 0 ${big} 1 ${p(r1, a1)}L${p(r0, a1)}A${r0},${r0} 0 ${big} 0 ${p(r0, a0)}Z`;
}

/** A bar square at its baseline and rounded at its data end. */
export function barPath(x0: number, x1: number, y: number, h: number, r = 4): string {
  const s = Math.sign(x1 - x0) || 1, k = Math.min(r, Math.abs(x1 - x0), h / 2);
  return `M${x0},${y}H${x1 - s * k}Q${x1},${y} ${x1},${y + k}V${y + h - k}Q${x1},${y + h} ${x1 - s * k},${y + h}H${x0}Z`;
}

/** Split points at blanks, so a missing season breaks the line instead of being drawn through. */
export function segments<T>(pts: T[], ok: (p: T) => boolean): T[][] {
  const out: T[][] = [[]];
  for (const p of pts) { if (ok(p)) out[out.length - 1].push(p); else if (out[out.length - 1].length) out.push([]); }
  return out.filter((s) => s.length);
}

/** For the middle of a sentence: "Market price" to "market price", but "UEFA" stays. */
export const lower = (s: string) => (/^[A-Z][a-z]/.test(s) ? s[0].toLowerCase() + s.slice(1) : s);
