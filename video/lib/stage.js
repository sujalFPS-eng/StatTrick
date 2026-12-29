/* The studio every video is filmed in: a floodlit night pitch, footballs, shirts, and the flat layer with captions and titles.
   Nothing here runs on real time. A video is a function of t (seconds), so a frame looks the same every time it is drawn. */
import * as THREE from "three";
export { THREE };
export const W = 1080, H = 1920, FPS = 30;
export const C = { night: "#0E1424", blue: "#2448E0", sky: "#8FA4F5", orange: "#FF7A1A", peach: "#FFC59A", white: "#FFFFFF", grey: "#8B93A9", red: "#E5383B", green: "#19A974" };
/** Phones cover the top 200 px, the bottom 420 px and the right 130 px of a vertical video with their own buttons. */
export const SAFE = { top: 215, bottom: 1500, left: 70, right: 950 };

export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, k) => a + (b - a) * k;
export const seg = (t, a, b) => clamp((t - a) / (b - a || 1e-6));
export const ease = (k) => (k < .5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2);
export const out = (k) => 1 - (1 - k) ** 3;
export const back = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : 1 + 2.4 * (k - 1) ** 3 + 1.4 * (k - 1) ** 2);
export const rnd = (i, s = 1) => { const x = Math.sin(i * 127.1 + s * 311.7) * 43758.5453; return x - Math.floor(x); };
/** Camera path: [[time, [x,y,z], [lookX,lookY,lookZ]], ...], eased between stops. */
export function fly(cam, t, stops) {
  let i = 0; while (i < stops.length - 2 && t >= stops[i + 1][0]) i++;
  const [a, b] = [stops[i], stops[Math.min(i + 1, stops.length - 1)]], k = ease(seg(t, a[0], b[0])), at = [0, 1, 2].map((j) => lerp(a[2][j], b[2][j], k));
  cam.position.set(...[0, 1, 2].map((j) => lerp(a[1][j], b[1][j], k))); cam.lookAt(...at);
}
export const shake = (cam, t, at, power = .35, len = .45) => { const k = t < at ? 0 : 1 - seg(t, at, at + len); if (k) { cam.position.x += Math.sin(t * 91) * power * k; cam.position.y += Math.sin(t * 117 + 1) * power * k; } };

/* ---------- things ---------- */
const canvas = (w, h) => Object.assign(document.createElement("canvas"), { width: w, height: h });
const texture = (c) => { const x = new THREE.CanvasTexture(c); x.colorSpace = THREE.SRGBColorSpace; x.anisotropy = 8; return x; };

/** A football: the 32 panels of the classic ball, painted by asking which panel each point is nearest to. */
export function ballTexture(panel, spot, seam = spot) {
  const w = 1024, h = 512, c = canvas(w, h), g = c.getContext("2d"), im = g.createImageData(w, h), p = (1 + 5 ** .5) / 2;
  const unit = (v) => { const l = Math.hypot(...v); return v.map((x) => x / l); }, rgb = (s) => [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16));
  const pent = [], hex = []; for (const a of [-1, 1]) for (const b of [-1, 1]) { pent.push([0, a, b * p], [a, b * p, 0], [b * p, 0, a]); hex.push([0, a / p, b * p], [a / p, b * p, 0], [b * p, 0, a / p]); for (const d of [-1, 1]) hex.push([a, b, d]); }
  const P = pent.map(unit), X = hex.map(unit), A = rgb(panel), B = rgb(spot), S = rgb(seam);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const th = (y + .5) / h * Math.PI, ph = x / w * 2 * Math.PI, v = [-Math.cos(ph) * Math.sin(th), Math.cos(th), Math.sin(ph) * Math.sin(th)], dot = (q) => q[0] * v[0] + q[1] * v[1] + q[2] * v[2];
    let d5 = -1, h1 = -1, h2 = -1; for (const q of P) d5 = Math.max(d5, dot(q)); for (const q of X) { const d = dot(q); if (d > h1) { h2 = h1; h1 = d; } else if (d > h2) h2 = d; }
    const five = Math.acos(d5) - .345, six = Math.acos(h2) - Math.acos(h1), col = five < 0 ? B : six < .035 || five < .02 ? S : A, i = (y * w + x) * 4;
    im.data.set([...col, 255], i);
  }
  g.putImageData(im, 0, 0); return texture(c);
}
let orangeTex; const orangeMap = () => (orangeTex ??= ballTexture("#FF7A1A", "#0E1424"));
const LOOKS = { white: ["#F4F6FB", "#1B2440", "#9AA3BA"], orange: ["#FF7A1A", "#0E1424"], blue: ["#3D63FF", "#0B1330"], grey: ["#6E7790", "#2A3249"] }, mats = {};
export const ballMat = (look) => (mats[look] ??= new THREE.MeshStandardMaterial({ map: ballTexture(...LOOKS[look]), roughness: .38, metalness: .02, ...(look === "orange" ? { emissive: "#fff", emissiveMap: orangeMap(), emissiveIntensity: .22 } : {}) }));
const round = new THREE.SphereGeometry(.5, 40, 24);
export const ball = (look = "white", d = 1) => { const m = new THREE.Mesh(round, ballMat(look)); m.scale.setScalar(d); m.castShadow = m.receiveShadow = true; return m; };
/** Many balls drawn at once. set(i, x, y, z, size, spin). */
export function balls(n, look = "white") {
  const m = new THREE.InstancedMesh(round, ballMat(look), n), o = new THREE.Object3D(); m.castShadow = m.receiveShadow = true; m.frustumCulled = false;
  m.place = (i, x, y, z, s = 1, spin = 0) => { o.position.set(x, y, z); o.scale.setScalar(Math.max(s, 1e-4)); o.rotation.set(spin + i * 1.7, i * 2.3, spin * .6); o.updateMatrix(); m.setMatrixAt(i, o.matrix); m.instanceMatrix.needsUpdate = true; };
  for (let i = 0; i < n; i++) m.place(i, 0, -99, 0, 0); return m;
}

function cloth(g, w, h, kit) {
  g.fillStyle = kit.base; g.fillRect(0, 0, w, h);
  if (kit.stripes) { g.fillStyle = kit.stripes; const n = kit.n ?? 7; for (let i = 1; i < n; i += 2) g.fillRect(i * w / n, 0, w / n, h); }
  if (kit.hoops) { g.fillStyle = kit.hoops; for (let i = 1; i < 9; i += 2) g.fillRect(0, i * h / 9, w, h / 9); }
  if (kit.sash) { g.fillStyle = kit.sash; g.fillRect(0, h * .36, w, h * .16); }
  const s = g.createLinearGradient(0, 0, w, 0); s.addColorStop(0, "rgba(0,0,0,.28)"); s.addColorStop(.25, "rgba(255,255,255,.07)"); s.addColorStop(.6, "rgba(0,0,0,0)"); s.addColorStop(1, "rgba(0,0,0,.3)"); g.fillStyle = s; g.fillRect(0, 0, w, h);
}
const outline = (() => { const s = new THREE.Shape(); s.moveTo(-.42, -1); s.lineTo(.42, -1); s.lineTo(.44, .3); s.lineTo(.74, .02); s.lineTo(.98, .34); s.lineTo(.56, .86); s.quadraticCurveTo(.4, .95, .22, 1); s.quadraticCurveTo(0, .8, -.22, 1); s.quadraticCurveTo(-.4, .95, -.56, .86); s.lineTo(-.98, .34); s.lineTo(-.74, .02); s.lineTo(-.44, .3); s.closePath(); return s; })();
const shirtGeo = new THREE.ExtrudeGeometry(outline, { depth: .2, bevelEnabled: true, bevelSize: .035, bevelThickness: .06, bevelSegments: 3, curveSegments: 10 });
{ shirtGeo.translate(0, 0, -.1); const p = shirtGeo.attributes.position, uv = shirtGeo.attributes.uv; for (let i = 0; i < p.count; i++) uv.setXY(i, (p.getX(i) + 1) / 2, (p.getY(i) + 1) / 2); }
/** A plain shirt in club colours with a name and number. No badge and no sponsor, on purpose. */
export function shirt(kit, name = "", number = "") {
  const c = canvas(768, 768), g = c.getContext("2d"); cloth(g, 768, 768, kit);
  g.textAlign = "center"; g.fillStyle = kit.ink ?? "#fff"; g.strokeStyle = kit.edge ?? "rgba(0,0,0,.45)"; g.lineJoin = "round";
  if (name) { let s = 78; g.font = `700 ${s}px Grotesk`; while (g.measureText(name).width > 330) g.font = `700 ${--s}px Grotesk`; g.lineWidth = 9; g.strokeText(name, 384, 236); g.fillText(name, 384, 236); }
  let n = 330; g.font = `700 ${n}px Grotesk`; while (g.measureText(number).width > 285) g.font = `700 ${n -= 6}px Grotesk`; g.lineWidth = 18; g.strokeText(number, 384, 545); g.fillText(number, 384, 545);
  const m = new THREE.Mesh(shirtGeo, new THREE.MeshStandardMaterial({ map: texture(c), roughness: .72, side: THREE.DoubleSide })); m.castShadow = true; m.receiveShadow = true; return m;
}
export const KITS = {
  barca: { base: "#A50044", stripes: "#0B3B8C", n: 7, ink: "#FFD23F" }, madrid: { base: "#F5F6FA", ink: "#1E2A5A", edge: "rgba(255,255,255,.6)" }, inter: { base: "#0A4FB3", stripes: "#10131C", n: 7 }, lens: { base: "#D9A200", stripes: "#C8102E", n: 5 },
  roma: { base: "#8E1F2F", ink: "#F0BC42" }, bayern: { base: "#D3122E" }, forest: { base: "#C8102E" }, lyon: { base: "#F5F6FA", sash: "#1E3A8A", ink: "#C8102E", edge: "rgba(255,255,255,.7)" }, villarreal: { base: "#FFD400", ink: "#0B2F6B", edge: "rgba(255,255,255,.5)" }, fiorentina: { base: "#5B2C91" }, auxerre: { base: "#F5F6FA", ink: "#1E4FA3", edge: "rgba(255,255,255,.6)" },
  ghost: { base: "#39425C", ink: "#8C96B3" }, dark: { base: "#222A40", ink: "#6C7694" }, orange: { base: "#FF7A1A", ink: "#0E1424", edge: "rgba(255,255,255,.35)" }, night: { base: "#0E1424", ink: "#FF7A1A" }, atleti: { base: "#D32030", stripes: "#F5F6FA", n: 7, ink: "#12214F", edge: "rgba(255,255,255,.75)" }, france: { base: "#1B3A8C", ink: "#fff" },
};
/** Text standing in the scene. */
export function sign(text, { size = 1, color = "#fff", weight = 700, bg = null } = {}) {
  const c = canvas(8, 8), g = c.getContext("2d"), f = `${weight} 150px Grotesk`; g.font = f; const w = Math.ceil(g.measureText(text).width) + 80; c.width = w; c.height = 210;
  g.font = f; g.textAlign = "center"; g.textBaseline = "middle"; if (bg) { g.fillStyle = bg; g.beginPath(); g.roundRect(0, 0, w, 210, 60); g.fill(); } g.fillStyle = color; g.fillText(text, w / 2, 112);
  const m = new THREE.Mesh(new THREE.PlaneGeometry(size * w / 210, size), new THREE.MeshBasicMaterial({ map: texture(c), transparent: true, depthWrite: false, toneMapped: false })); m.renderOrder = 5; return m;
}
function glow() { const c = canvas(256, 256), g = c.getContext("2d"), r = g.createRadialGradient(128, 128, 0, 128, 128, 128); r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(.12, "rgba(210,224,255,.75)"); r.addColorStop(.4, "rgba(90,125,255,.2)"); r.addColorStop(1, "rgba(40,70,220,0)"); g.fillStyle = r; g.fillRect(0, 0, 256, 256); return texture(c); }
let glowTex;
export const flare = (size, color = "#fff", o = 1) => { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: (glowTex ??= glow()), color, transparent: true, opacity: o, blending: THREE.AdditiveBlending, depthWrite: false, fog: false })); s.scale.setScalar(size); return s; };

/** The stadium: sky, floodlights, crowd lights and a pitch (or a plain dark floor). */
export function arena({ pitch = true, fog = [60, 190] } = {}) {
  const s = new THREE.Scene(); s.background = new THREE.Color("#0A1022"); s.fog = new THREE.Fog("#142769", ...fog);
  const sky = canvas(8, 512), g = sky.getContext("2d"), r = g.createLinearGradient(0, 0, 0, 512); r.addColorStop(0, "#050814"); r.addColorStop(.3, "#0A1230"); r.addColorStop(.49, "#142769"); r.addColorStop(1, "#142769"); g.fillStyle = r; g.fillRect(0, 0, 8, 512);
  const dome = new THREE.Mesh(new THREE.SphereGeometry(300, 32, 24), new THREE.MeshBasicMaterial({ map: texture(sky), side: THREE.BackSide, fog: false })); s.add(dome);
  for (const [x, z] of [[-70, -120], [70, -120], [-120, -40], [120, -40], [-90, 90], [90, 90]]) { const f = flare(46, "#DDE6FF", .85); f.position.set(x, 62, z); s.add(f); for (let i = 0; i < 4; i++) { const b = flare(9, "#fff"); b.position.set(x + (i - 1.5) * 5, 62, z); s.add(b); } }
  const pts = new Float32Array(2400), n = 800; for (let i = 0; i < n; i++) { const a = rnd(i) * 6.283, d = 105 + rnd(i, 2) * 45; pts.set([Math.cos(a) * d, 6 + rnd(i, 3) * 30, Math.sin(a) * d], i * 3); }
  const pg = new THREE.BufferGeometry(); pg.setAttribute("position", new THREE.BufferAttribute(pts, 3)); s.add(new THREE.Points(pg, new THREE.PointsMaterial({ color: "#7F97FF", size: .7, transparent: true, opacity: .5, fog: false })));
  const c = canvas(1024, 1536), q = c.getContext("2d");
  if (pitch) { for (let i = 0; i < 12; i++) { q.fillStyle = i % 2 ? "#0F5A3C" : "#0C4E35"; q.fillRect(0, i * 128, 1024, 128); } q.strokeStyle = "rgba(255,255,255,.8)"; q.lineWidth = 6; const X = (m) => 60 + m / 68 * 904, Y = (m) => 60 + m / 105 * 1416; q.strokeRect(X(0), Y(0), 904, 1416); q.beginPath(); q.moveTo(X(0), Y(52.5)); q.lineTo(X(68), Y(52.5)); q.stroke(); q.beginPath(); q.arc(X(34), Y(52.5), 122, 0, 7); q.stroke(); for (const e of [0, 1]) { const y = (m) => Y(e ? 105 - m : m), box = (w, d) => { q.beginPath(); q.moveTo(X(34 - w / 2), y(0)); q.lineTo(X(34 - w / 2), y(d)); q.lineTo(X(34 + w / 2), y(d)); q.lineTo(X(34 + w / 2), y(0)); q.stroke(); }; box(40.3, 16.5); box(18.3, 5.5); } }
  else { q.fillStyle = "#0B1230"; q.fillRect(0, 0, 1024, 1536); }
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(pitch ? 76.9 : 700, pitch ? 113.9 : 700), new THREE.MeshStandardMaterial({ map: pitch ? texture(c) : null, color: pitch ? "#fff" : "#101A45", roughness: pitch ? .95 : .55, metalness: pitch ? 0 : .25 })); floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; s.add(floor); s.floor = floor;
  if (pitch) { const b = new THREE.Mesh(new THREE.PlaneGeometry(700, 700), new THREE.MeshStandardMaterial({ color: "#071A1C", roughness: 1 })); b.rotation.x = -Math.PI / 2; b.position.y = -.05; s.add(b); }
  s.add(new THREE.HemisphereLight("#C9D6FF", "#1B2B66", 1.15));
  const key = new THREE.DirectionalLight("#FFF6E8", 2.7); key.position.set(18, 42, 30); key.castShadow = true; key.shadow.mapSize.set(2048, 2048); Object.assign(key.shadow.camera, { left: -26, right: 26, top: 34, bottom: -26, near: 1, far: 140 }); key.shadow.bias = -.0006; key.shadow.normalBias = .03; s.add(key, key.target); s.key = key;
  const rim = new THREE.DirectionalLight("#5F82FF", 1.9); rim.position.set(-30, 24, -34); s.add(rim, rim.target);
  /** Shadows are only drawn near this point: move it with the camera. */
  s.focus = (x, y, z) => { key.target.position.set(x, y, z); key.position.set(x + 18, y + 38, z + 30); };
  return s;
}
export const camera = (fov = 40) => new THREE.PerspectiveCamera(fov, W / H, .1, 700);
/** Rain of small paper squares from time `at`. */
export function confetti(n = 260) {
  const m = new THREE.InstancedMesh(new THREE.PlaneGeometry(.22, .34), new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, toneMapped: false }), n), o = new THREE.Object3D(), k = new THREE.Color(); m.frustumCulled = false;
  for (let i = 0; i < n; i++) m.setColorAt(i, k.set([C.orange, C.white, C.sky, C.blue][i % 4]));
  m.run = (t, at, x, y, z, spread = 6) => { const d = t - at; for (let i = 0; i < n; i++) { if (d < 0) o.scale.setScalar(0); else { const a = rnd(i) * 6.283, v = 3 + rnd(i, 2) * spread; o.scale.setScalar(1); o.position.set(x + Math.cos(a) * v * out(clamp(d / 1.3)), y + (5 + rnd(i, 3) * 7) * out(clamp(d / .9)) - 2.3 * d * d, z + Math.sin(a) * v * out(clamp(d / 1.3))); o.rotation.set(d * 6 * rnd(i, 4), d * 7 * rnd(i, 5), i); } o.updateMatrix(); m.setMatrixAt(i, o.matrix); } m.instanceMatrix.needsUpdate = true; }; return m;
}

/* ---------- the flat layer ---------- */
const small = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"], tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"];
const said = (n) => (n < 20 ? small[n] : n < 100 ? tens[Math.floor(n / 10)] + (n % 10 ? small[n % 10] : "") : small[Math.floor(n / 100)] + "hundredand" + (n % 100 ? said(n % 100) : ""));
const weight = (w) => w.replace(/\d+/g, (d) => (+d < 1000 ? said(+d) : d)).replace(/[^\p{L}\d]/gu, "").length + .6;
/** When each word of the written line is spoken: the words Whisper heard, matched by how far through the line they are. */
export function wordTimes(line) {
  const heard = [], total = line.words.reduce((a, w) => a + weight(w[0]), 0); let sum = 0; for (const [w, s, e] of line.words) { heard.push([sum / total, s], [(sum += weight(w)) / total, e]); }
  const at = (f) => { for (let i = 1; i < heard.length; i++) if (f <= heard[i][0]) { const [a, b] = [heard[i - 1], heard[i]]; return b[0] === a[0] ? b[1] : lerp(a[1], b[1], (f - a[0]) / (b[0] - a[0])); } return line.end; };
  const ws = line.text.split(" "), all = ws.reduce((a, w) => a + weight(w), 0); let c = 0; return ws.map((w) => { const s = at(c / all + 1e-4); c += weight(w); return { w, s, e: at(c / all) }; });
}
export class Flat {
  constructor(g, timeline) {
    this.g = g; this.chunks = [];
    for (const l of timeline.lines) { let cur = []; const words = wordTimes(l), push = () => { if (cur.length) this.chunks.push(cur); cur = []; }; for (const x of words) { if (cur.length && (cur.map((y) => y.w).join(" ") + " " + x.w).length > 21) push(); cur.push(x); if (/[.?!,:]$/.test(x.w)) push(); } push(); }
    this.chunks.forEach((c, i) => { const n = this.chunks[i + 1]; c.from = c[0].s; c.to = n ? Math.min(n[0].s, c[c.length - 1].e + .5) : c[c.length - 1].e + .4; });
  }
  font(size, weight = 700, face = "Grotesk") { this.g.font = `${weight} ${size}px ${face}`; }
  text(s, x, y, { size = 60, color = C.white, align = "center", weight = 700, alpha = 1, scale = 1, max = 0, shadow = true, rot = 0 } = {}) {
    const g = this.g; if (alpha <= 0 || scale <= 0) return; g.save(); g.globalAlpha = alpha; g.translate(x, y); g.rotate(rot); g.scale(scale, scale); this.font(size, weight); if (max) while (g.measureText(s).width > max && size > 20) this.font(--size, weight);
    g.textAlign = align; g.textBaseline = "alphabetic"; if (shadow) { g.shadowColor = "rgba(5,8,20,.75)"; g.shadowBlur = 26; g.shadowOffsetY = 4; } g.fillStyle = color; g.fillText(s, 0, 0); g.restore();
  }
  /** Lines of [text, color] pairs, stacked. */
  title(lines, y, k = 1, { size = 104, gap = 1.06, x = W / 2, max = 900 } = {}) { lines.forEach((l, i) => { const [s, color] = Array.isArray(l) ? l : [l, C.white]; const q = back(clamp(k * 1.6 - i * .25)); this.text(s, x, y + i * size * gap, { size, color, scale: .7 + .3 * q, alpha: clamp(q * 1.5), max }); }); }
  pill(s, x, y, { size = 44, bg = C.blue, color = C.white, k = 1, pad = 30, alpha = 1, align = "center" } = {}) { if (k <= 0 || alpha <= 0) return; const g = this.g; g.save(); this.font(size); const w = g.measureText(s).width + pad * 2, h = size * 1.62; g.translate(align === "left" ? x + w / 2 : x, y); g.scale(back(k), back(k)); g.globalAlpha = alpha; g.fillStyle = bg; g.beginPath(); g.roundRect(-w / 2, -h / 2, w, h, h / 2); g.fill(); g.fillStyle = color; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(s, 0, size * .06); g.restore(); }
  shade(y0, y1, a0, a1) { const g = this.g, r = g.createLinearGradient(0, y0, 0, y1); r.addColorStop(0, `rgba(7,10,24,${a0})`); r.addColorStop(1, `rgba(7,10,24,${a1})`); g.fillStyle = r; g.fillRect(0, Math.min(y0, y1), W, Math.abs(y1 - y0)); }
  flash(t, at, color = "255,255,255", power = .55, len = .3) { const k = t < at ? 0 : 1 - seg(t, at, at + len); if (k > 0) { this.g.fillStyle = `rgba(${color},${power * k * k})`; this.g.fillRect(0, 0, W, H); } }
  /** One line, a few words at a time, the word being said in orange. */
  captions(t, y = 1410) {
    const c = this.chunks.find((x) => t >= x.from - .04 && t < x.to); if (!c) return; const g = this.g; let size = 76; this.font(size); const all = c.map((x) => x.w).join(" "); while (g.measureText(all).width > 860) this.font(--size);
    const w = g.measureText(all).width, sp = g.measureText(" ").width, k = back(seg(t, c.from - .04, c.from + .12)); g.save(); g.translate(W / 2, y); g.scale(.9 + .1 * k, .9 + .1 * k); g.fillStyle = "rgba(9,13,30,.82)"; g.beginPath(); g.roundRect(-w / 2 - 34, -size * .98, w + 68, size * 1.46, 26); g.fill(); g.textAlign = "left"; let x = -w / 2; for (const q of c) { g.fillStyle = t >= q.s - .03 && t < Math.max(q.e, q.s + .12) ? C.orange : C.white; g.fillText(q.w, x, 0); x += g.measureText(q.w).width + sp; } g.restore();
  }
  /** The logo: the S with its ball, and the name. */
  logo(x, y, h, { name = true, alpha = 1 } = {}) {
    const g = this.g, s = h / 760; g.save(); g.globalAlpha = alpha; g.translate(x, y); g.save(); g.scale(s, s); g.translate(-200, -120); g.strokeStyle = "#fff"; g.lineWidth = 122; g.lineCap = "round"; g.stroke(new Path2D("M262 690C325 822 678 832 678 655C678 495 318 535 318 372C318 232 486 196 572 236"));
    g.beginPath(); g.arc(738, 322, 112, 0, 7); g.fillStyle = C.orange; g.fill(); g.clip(); g.fillStyle = C.night; for (const p of ["754.1,277.8 785,323.6 751,367.2 699,348.3 700.9,293", "764,250.4 804.9,252.7 824.4,219 738,187.6 731.3,225.9", "814.1,324.7 824.6,364.2 862.6,372.3 865.8,280.5 827.3,285.9", "759,395.2 724.6,417.4 728.6,456.1 817,430.7 799.9,395.8", "674.9,364.6 643.1,338.7 607.6,354.5 659,430.7 687,403.7", "678,275.1 692.8,237 666.8,208 610.2,280.5 644.5,298.7"]) g.fill(new Path2D("M" + p.split(" ").join("L") + "Z")); g.restore();
    if (name) { this.font(h * .62); g.fillStyle = "#fff"; g.textAlign = "left"; g.textBaseline = "alphabetic"; g.fillText("stattrick", h * .96, h * .72); } g.restore();
  }
  /** Small and always there, clear of every app's buttons. */
  label(alpha = .95) { this.logo(SAFE.left, SAFE.top, 54, { alpha }); }
  endCard(t, at, line, sub = "Live at stattrick.vercel.app") {
    const k = seg(t, at, at + .5); if (!k) return; const g = this.g, live = 1 + .012 * Math.sin((t - at) * 2.4) + .008 * (t - at); g.save(); g.translate(W / 2, 780); g.scale(live, live); g.translate(-W / 2, -780); g.fillStyle = `rgba(36,72,224,${out(k)})`; const h = lerp(0, 620, back(k)); g.beginPath(); g.roundRect(60, 780 - h / 2, 960, h, 56); g.fill(); if (k < .5) return g.restore(); const a = seg(k, .5, 1);
    this.font(150 * .62); this.logo(W / 2 - (150 * .96 + g.measureText("stattrick").width) / 2, 540, 150, { alpha: a }); this.text(line, W / 2, 815, { size: 62, alpha: a, max: 860, shadow: false }); this.pill(sub, W / 2, 920, { bg: C.orange, color: C.night, size: 54, k: seg(t, at + .35, at + .7) }); this.text("Follow so you don’t miss it", W / 2, 1035, { size: 42, alpha: a, color: "#DCE4FF", shadow: false }); g.restore();
  }
}
/** Start time of a line, or of a word in it. */
export function clock(timeline) { const by = Object.fromEntries(timeline.lines.map((l) => [l.id, l])); const f = (id, word) => { const l = by[id]; if (!l) throw Error(`no line ${id}`); if (!word) return l.start; const w = wordTimes(l).find((x) => x.w.toLowerCase().includes(word.toLowerCase())); if (!w) throw Error(`no word ${word} in ${id}`); return w.s; }; f.end = (id) => (id ? by[id].end : timeline.end); /** The word if it is in the line, otherwise the start of the line. */ f.or = (id, word) => { try { return f(id, word); } catch { return f(id); } }; return f; }
