/* A tactics board seen from behind the attack: players are discs, runs and passes draw themselves. Pitch metres: x 0 to 68 (left to right), y 0 (halfway line) to 52.5 (the goal). */
import { C, W, clamp, ease, lerp, out, back, seg } from "./stage.js";
const P = .62;
/** Where something is at time t: [[time, x, y], ...], eased between stops. */
export const run = (t, stops) => { let i = 0; while (i < stops.length - 2 && t >= stops[i + 1][0]) i++; const a = stops[i], b = stops[Math.min(i + 1, stops.length - 1)], k = ease(seg(t, a[0], b[0])); return [lerp(a[1], b[1], k), lerp(a[2], b[2], k)]; };
export class Board {
  constructor(g, { top = 470, bottom = 1290, width = 880, cx = 520, alpha = 1, flip = false } = {}) { Object.assign(this, { g, top, bottom, width, cx, alpha, flip }); }          // flip: the same move on the other wing
  at(x, y) { if (this.flip) x = 68 - x; const d = y / 52.5, s = 1 / (1 + P * d); return [this.cx + (x - 34) / 68 * this.width * s, this.bottom - (this.bottom - this.top) * d * (1 + P) * s, s]; }
  path(pts, close = false) { const g = this.g; g.beginPath(); pts.forEach(([x, y], i) => { const [a, b] = this.at(x, y); i ? g.lineTo(a, b) : g.moveTo(a, b); }); if (close) g.closePath(); }
  pitch() {
    const g = this.g; g.save(); g.globalAlpha = this.alpha;
    for (let i = 0; i < 7; i++) { this.path([[0, i * 7.5], [68, i * 7.5], [68, i * 7.5 + 7.5], [0, i * 7.5 + 7.5]], true); g.fillStyle = i % 2 ? "#16296F" : "#122259"; g.fill(); }
    g.strokeStyle = "rgba(196,210,255,.75)"; g.lineWidth = 4; g.lineJoin = "round"; const line = (p, c) => { this.path(p, c); g.stroke(); }, arc = (cx, cy, r, a, b) => line([...Array(33)].map((_, i) => { const q = lerp(a, b, i / 32); return [cx + r * Math.cos(q), cy + r * Math.sin(q)]; }));
    line([[0, 0], [68, 0], [68, 52.5], [0, 52.5]], true); line([[13.85, 52.5], [13.85, 36], [54.15, 36], [54.15, 52.5]]); line([[24.85, 52.5], [24.85, 47], [43.15, 47], [43.15, 52.5]]); arc(34, 0, 9.15, 0, Math.PI); arc(34, 41.5, 9.15, Math.PI + .643, 2 * Math.PI - .643);
    const [a, b] = this.at(30.3, 52.5), [c] = this.at(37.7, 52.5); g.lineWidth = 7; g.strokeStyle = "#fff"; g.strokeRect(a, b - 46, c - a, 46); g.restore();
  }
  zone(pts, color = "255,122,26", k = 1) { if (k <= 0) return; const g = this.g; g.save(); g.globalAlpha = k * this.alpha; this.path(pts, true); g.fillStyle = `rgba(${color},.3)`; g.fill(); g.setLineDash([16, 12]); g.lineWidth = 5; g.strokeStyle = `rgba(${color},.95)`; g.stroke(); g.restore(); }
  /** A run (solid) or a pass (dashed) through these points, drawn up to k, with an arrow head. */
  arrow(pts, k, { color = C.orange, dash = false, width = 11, alpha = 1 } = {}) {
    if (k <= 0) return; const g = this.g, n = 40, q = (u) => { if (pts.length < 3) return [lerp(pts[0][0], pts[1][0], u), lerp(pts[0][1], pts[1][1], u)]; const v = 1 - u; return [0, 1].map((j) => v * v * pts[0][j] + 2 * u * v * pts[1][j] + u * u * pts[2][j]); };
    const s = [...Array(Math.max(2, Math.ceil(n * k) + 1))].map((_, i, a) => this.at(...q(i / (a.length - 1) * k))); g.save(); g.globalAlpha = alpha * this.alpha; g.strokeStyle = g.fillStyle = color; g.lineWidth = width; g.lineCap = "round"; g.shadowColor = color; g.shadowBlur = 18; if (dash) g.setLineDash([4, 24]); g.beginPath(); s.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke();
    const e = s[s.length - 1], f = s[Math.max(0, s.length - 4)], r = Math.atan2(e[1] - f[1], e[0] - f[0]); g.setLineDash([]); g.translate(e[0], e[1]); g.rotate(r); g.beginPath(); g.moveTo(30, 0); g.lineTo(-12, -21); g.lineTo(-12, 21); g.fill(); g.restore();
  }
  /** A player. Pop k from 0 to 1. */
  man([x, y], { color = C.blue, label = "", name = "", k = 1, size = 40, glow = 0, ring = "rgba(255,255,255,.9)", ink = "#fff" } = {}) {
    if (k <= 0) return; const g = this.g, [a, b, s] = this.at(x, y), r = size * (.55 + .5 * s) * back(k); g.save(); g.globalAlpha = this.alpha; g.fillStyle = "rgba(3,6,20,.5)"; g.beginPath(); g.ellipse(a + 5, b + r * .32, r * 1.05, r * .5, 0, 0, 7); g.fill();
    if (glow > 0) { const q = g.createRadialGradient(a, b, r * .6, a, b, r * 2.7); q.addColorStop(0, `rgba(255,122,26,${.75 * glow})`); q.addColorStop(1, "rgba(255,122,26,0)"); g.fillStyle = q; g.beginPath(); g.arc(a, b, r * 2.7, 0, 7); g.fill(); }
    g.fillStyle = "rgba(0,0,0,.35)"; g.beginPath(); g.arc(a, b, r, 0, 7); g.fill(); g.fillStyle = color; g.beginPath(); g.arc(a, b - r * .16, r, 0, 7); g.fill(); g.lineWidth = Math.max(3, r * .1); g.strokeStyle = ring; g.stroke();
    if (label) { g.fillStyle = ink; g.font = `700 ${r * 1.05}px Grotesk`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(label, a, b - r * .1); }
    if (name) { g.font = "700 38px Grotesk"; const w = g.measureText(name).width + 34; g.fillStyle = "rgba(9,13,30,.88)"; g.beginPath(); g.roundRect(a - w / 2, b + r + 8, w, 54, 14); g.fill(); g.fillStyle = "#fff"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(name, a, b + r + 37); } g.restore();
  }
  ball([x, y], lift = 0) { const g = this.g, [a, b, s] = this.at(x, y), r = 15 * (.55 + .5 * s) + lift * 5; g.save(); g.globalAlpha = this.alpha; g.fillStyle = "rgba(3,6,20,.5)"; g.beginPath(); g.ellipse(a + 3, b + 8, r, r * .5, 0, 0, 7); g.fill(); g.fillStyle = "#fff"; g.shadowColor = "#fff"; g.shadowBlur = 14; g.beginPath(); g.arc(a, b - lift * 60, r, 0, 7); g.fill(); g.restore(); }
}
