/** Draws our chart SVGs on a canvas. Serialising an SVG into an <img> loses the page's fonts; drawing it
 *  ourselves uses the fonts already loaded and is fast enough to animate. Covers the elements the charts use. */
export type Draw = (c: CanvasRenderingContext2D) => void;

interface Ink { fill: string; stroke: string; width: number; dash: number[]; cap: CanvasLineCap; join: CanvasLineJoin; fillA: number; strokeA: number; size: number; weight: string; anchor: string; family: string }
const START: Ink = { fill: "#000", stroke: "none", width: 1, dash: [], cap: "butt", join: "miter", fillA: 1, strokeA: 1, size: 12, weight: "400", anchor: "start", family: "sans-serif" };

const n = (el: Element, a: string, d = 0) => { const v = parseFloat(el.getAttribute(a) ?? ""); return Number.isFinite(v) ? v : d; };
function inherit(el: Element, up: Ink): Ink {
  const s = (a: string, d: string) => el.getAttribute(a) ?? d;
  return { fill: s("fill", up.fill), stroke: s("stroke", up.stroke), width: n(el, "stroke-width", up.width), dash: el.hasAttribute("stroke-dasharray") ? el.getAttribute("stroke-dasharray")!.split(/[ ,]+/).map(Number).filter(Number.isFinite) : up.dash,
    cap: s("stroke-linecap", up.cap) as CanvasLineCap, join: s("stroke-linejoin", up.join) as CanvasLineJoin, fillA: n(el, "fill-opacity", up.fillA), strokeA: n(el, "stroke-opacity", up.strokeA),
    size: n(el, "font-size", up.size), weight: s("font-weight", up.weight), anchor: s("text-anchor", up.anchor), family: s("font-family", up.family) };
}

function shape(el: Element): Path2D | null {
  const p = new Path2D();
  switch (el.localName) {
    case "rect": {
      const w = n(el, "width"), h = n(el, "height"), r = Math.min(n(el, "rx"), w / 2, h / 2);
      if (w <= 0 || h <= 0) return null;
      if (r > 0) p.roundRect(n(el, "x"), n(el, "y"), w, h, r); else p.rect(n(el, "x"), n(el, "y"), w, h);
      return p;
    }
    case "circle": p.arc(n(el, "cx"), n(el, "cy"), Math.max(0, n(el, "r")), 0, 2 * Math.PI); return p;
    case "ellipse": p.ellipse(n(el, "cx"), n(el, "cy"), n(el, "rx"), n(el, "ry"), 0, 0, 2 * Math.PI); return p;
    case "line": p.moveTo(n(el, "x1"), n(el, "y1")); p.lineTo(n(el, "x2"), n(el, "y2")); return p;
    case "path": return new Path2D(el.getAttribute("d") ?? "");
    case "polyline": case "polygon": return new Path2D(`M${el.getAttribute("points") ?? ""}${el.localName === "polygon" ? "Z" : ""}`);
  }
  return null;
}

const byRef = (root: Element, v: string | null) => { const id = v?.match(/^url\(["']?#(.+?)["']?\)$/)?.[1]; return id ? [...root.querySelectorAll("[id]")].find((e) => e.id === id) : undefined; };
/** A <pattern> as a canvas pattern, drawn at 4x so hatching stays sharp. */
function tile(root: Element, pat: Element): CanvasPattern | string {
  const k = 4, cv = document.createElement("canvas"), c = cv.getContext("2d")!;
  cv.width = n(pat, "width", 8) * k; cv.height = n(pat, "height", 8) * k;
  c.scale(k, k);
  for (const e of pat.children) walk(root, e, START).forEach((d) => d(c));
  const made = c.createPattern(cv, "repeat");
  made?.setTransform(new DOMMatrix(cssTransform(pat.getAttribute("patternTransform"))).scale(1 / k));
  return made ?? "transparent";
}
/** SVG transform text to what DOMMatrix reads: units, and rotate about a point spelled out. */
const cssTransform = (t: string | null) => (t ?? "").replace(/(\w+)\(([^)]*)\)/g, (_, f: string, a: string) => {
  const v = a.trim().split(/[ ,]+/);
  if (f === "translate") return `translate(${v[0]}px,${v[1] ?? 0}px)`;
  if (f === "rotate") return v.length === 3 ? `translate(${v[1]}px,${v[2]}px) rotate(${v[0]}deg) translate(${-+v[1]}px,${-+v[2]}px)` : `rotate(${v[0]}deg)`;
  return `${f}(${v.join(",")})`;
});

function walk(root: Element, el: Element, up: Ink): Draw[] {
  if (el.localName === "defs" || el.localName === "title") return [];
  const ink = inherit(el, up), out: Draw[] = [];
  if (el.localName === "g") el.childNodes.forEach((k) => k instanceof Element && out.push(...walk(root, k, ink)));
  else if (el.localName === "text") {
    const text = (el.textContent ?? "").replace(/\s+/g, " ").trim(), x = n(el, "x"), y = n(el, "y") + n(el, "dy") * ink.size;      // our dy is always in em
    const font = `${ink.weight} ${ink.size}px ${ink.family}`, align: CanvasTextAlign = ink.anchor === "middle" ? "center" : ink.anchor === "end" ? "right" : "left";
    out.push((c) => {
      c.font = font; c.textAlign = align;
      if (ink.stroke !== "none") { c.strokeStyle = ink.stroke; c.lineWidth = ink.width; c.lineJoin = ink.join; c.setLineDash([]); c.strokeText(text, x, y); }
      if (ink.fill !== "none") { c.fillStyle = ink.fill; c.fillText(text, x, y); }
    });
  } else {
    const p = shape(el);
    if (!p) return [];
    const pat = byRef(root, ink.fill), fill = pat ? tile(root, pat) : ink.fill;
    out.push((c) => {
      const a = c.globalAlpha;
      if (fill !== "none" && el.localName !== "line") { c.globalAlpha = a * ink.fillA; c.fillStyle = fill; c.fill(p); }
      if (ink.stroke !== "none" && ink.width > 0) {
        c.globalAlpha = a * ink.strokeA; c.strokeStyle = ink.stroke; c.lineWidth = ink.width; c.lineCap = ink.cap; c.lineJoin = ink.join; c.setLineDash(ink.dash);
        c.stroke(p);
      }
      c.globalAlpha = a;
    });
  }
  const opacity = n(el, "opacity", 1), move = el.getAttribute("transform"), clip = byRef(root, el.getAttribute("clip-path"));
  if (opacity === 1 && !move && !clip) return out;
  const m = move ? new DOMMatrix(cssTransform(move)) : null, area = clip?.firstElementChild ? shape(clip.firstElementChild) ?? new Path2D() : null;
  return [(c) => {
    c.save();
    if (m) c.transform(m.a, m.b, m.c, m.d, m.e, m.f);
    if (area) c.clip(area);
    c.globalAlpha *= opacity;
    out.forEach((d) => d(c));
    c.restore();
  }];
}

/** Reads the SVG now; the result can be drawn any number of times, also after the SVG has changed. */
export function compile(svg: SVGSVGElement): { w: number; h: number; draw: Draw } {
  const w = n(svg, "width"), h = n(svg, "height"), vb = (svg.getAttribute("viewBox") ?? `0 0 ${w} ${h}`).split(" ").map(Number);
  const ops = [...svg.children].flatMap((e) => walk(svg, e, inherit(svg, { ...START, fill: "#000" })));
  return { w, h, draw: (c) => { c.save(); c.scale(w / vb[2], h / vb[3]); ops.forEach((d) => d(c)); c.restore(); } };
}
