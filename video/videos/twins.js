/* Barcelona's eleven, each swapped for the closest player in style who plays the same position, costs under EUR 20M and has 450+ league minutes this season.
   Style match: StatTrick's similar-players model (18 per-match stats, last six seasons). Prices: FotMob estimates, Dec 2026. */
import { THREE, arena, camera, shirt, KITS, flare, sign, fly, shake, seg, ease, out, back, lerp, clamp, C, W } from "../lib/stage.js";
export const TEAM = [
  { p: "Joan García", a: ["J. GARCÍA", "1"], v: 43.2, q: "Paul Nardi", b: ["NARDI", "1"], club: "auxerre", w: .9, at: [0, 17] },
  { p: "Jules Koundé", a: ["KOUNDÉ", "23"], v: 53.2, q: "Nahuel Molina", b: ["MOLINA", "20"], club: "roma", w: 15.4, at: [9.2, 8] },
  { p: "Pau Cubarsí", a: ["CUBARSÍ", "5"], v: 143.8, q: "Manuel Akanji", b: ["AKANJI", "25"], club: "inter", w: 12.1, m: 92.6, at: [3.2, 10] },
  { p: "Eric García", a: ["E. GARCÍA", "24"], v: 46.6, q: "Carlos Augusto", b: ["AUGUSTO", "30"], club: "inter", w: 18.6, at: [-3.2, 10] },
  { p: "Gerard Martín", a: ["MARTÍN", "18"], v: 37.5, q: "Kim Min-jae", b: ["KIM", "3"], club: "bayern", w: 16.5, at: [-9.2, 8] },
  { p: "Pedri", a: ["PEDRI", "8"], v: 88.2, q: "Bernardo Silva", b: ["B. SILVA", "20"], club: "madrid", w: 15.3, m: 84.5, at: [-5, 1] },
  { p: "Rodri", a: ["RODRI", "16"], v: 53.2, q: "Xaver Schlager", b: ["SCHLAGER", "21"], club: "forest", w: 14.7, at: [0, 3.6] },
  { p: "Fermín López", a: ["FERMÍN", "7"], v: 96.3, q: "Florian Thauvin", b: ["THAUVIN", "10"], club: "lens", w: 3.6, m: 84.5, at: [5, 1] },
  { p: "Lamine Yamal", a: ["YAMAL", "10"], v: 209.4, q: "Ernest Nuamah", b: ["NUAMAH", "7"], club: "lyon", w: 13.8, m: 76.1, at: [8.6, -7] },
  { p: "Raphinha", a: ["RAPHINHA", "11"], v: 53.6, q: "Gerard Moreno", b: ["MORENO", "7"], club: "villarreal", w: 1.7, at: [0, -9.5] },
  { p: "Anthony Gordon", a: ["GORDON", "17"], v: 72.8, q: "Alieu Njie", b: ["NJIE", "25"], club: "fiorentina", w: 17.9, at: [-8.6, -7] },
];
const A = Math.round(TEAM.reduce((s, x) => s + x.v, 0)), B = Math.round(TEAM.reduce((s, x) => s + x.w, 0)), M = (v) => (v < 10 ? `€${v.toFixed(1)}M` : `€${Math.round(v)}M`);

export function make(T) {
  const s = arena({ fog: [50, 140] }), cam = camera(38), halo = flare(12, C.orange, 0), alarm = flare(34, C.red, 0); s.add(halo, alarm);
  const men = TEAM.map((x) => { const g = new THREE.Group(), f = shirt(KITS.barca, x.a[0], x.a[1]), k = shirt(KITS[x.club], x.b[0], x.b[1]); f.position.z = .16; k.position.z = -.16; k.rotation.y = Math.PI; g.add(f, k); x.at[0] *= .74; g.position.set(x.at[0], 2.3, x.at[1]); g.scale.setScalar(1.62); s.add(g); return g; });
  const wave = T("hook", "rebuilt"), rule = T("rule"), tw = T("twist"), yam = T("yam"), ask = T("ask"), cta = T("cta"), score = T("yam", "76");
  const duels = [["cub", 2, "Akanji"], ["fer", 7, "Florian"], ["ped", 5, "Bernardo"]].map(([id, i, w], n, a) => ({ i, from: T(id), flip: T(id, w), to: a[n + 1] ? T(a[n + 1][0]) : tw })), Y = 8, name = T("twist", "Lamine");
  const spin = (i, t) => {
    const w = wave + i * .09, a = Math.PI * back(seg(t, w, w + .55)), d = duels.find((x) => x.i === i);
    if (i === Y) { if (t < tw - .25) return a; if (t < name) return Math.PI * (1 + ease(seg(t, tw - .25, tw + .1))); if (t < yam) return 2 * Math.PI + Math.sin((t - name) * 9) * .1; if (t < score - .2) return 2 * Math.PI + Math.PI * 6 * ease(seg(t, yam, score - .2)) + Math.PI; if (t < T("yam", "You")) return 9 * Math.PI; return 9 * Math.PI + Math.PI * back(seg(t, T("yam", "You"), T("yam", "You") + .5)); }
    if (d && t > d.from - .35) return Math.PI + Math.PI * ease(seg(t, d.from - .35, d.from - .05)) + Math.PI * back(seg(t, d.flip - .08, d.flip + .45)); return a;
  };
  const front = (i, z = 15.5, y = 2.7) => { const [x, q] = TEAM[i].at; return [[x + .4, y + .7, q + z], [x, y - .1, q]]; };
  const wide = [[0, 32, 42], [0, 4.5, 2]], path = [[0, [3, 27, 40], [0, 5, 2]], [wave, [-2, 31, 41], [0, 4.5, 2]], [rule, ...wide], [duels[0].from - .45, [2, 32, 41], [0, 4.5, 2]]];
  for (const d of duels) { const [p, l] = front(d.i); path.push([d.from + .15, p, l], [d.to - .5, [p[0] - .9, p[1] + .1, p[2] - .9], l]); }
  const [yp, yl] = front(Y, 16); path.push([tw + .25, yp, yl], [yam, [yp[0], yp[1], yp[2] - 2.4], yl], [score, [yp[0] - 1.2, yp[1] - .7, yp[2] - 1.2], yl], [ask - .5, [yp[0], yp[1], yp[2] - 3.2], yl], [ask + .6, [-3, 29, 41], [0, 5, 2]], [cta + 4, [3, 31, 42], [0, 4.5, 2]]);
  function update(t) {
    const d = duels.find((x) => t >= x.from - .2 && t < x.to - .3), solo = d ? d.i : t > tw - .1 && t < ask - .3 ? Y : -1;
    men.forEach((g, i) => { const lift = Math.sin(clamp((t - wave - i * .09) / .55) * Math.PI) * 1.6; g.rotation.y = spin(i, t) + (solo < 0 ? 0 : 0); g.rotation.x = solo < 0 ? -.42 : -.05; g.position.y = 2.3 + lift + (t < 1.2 ? (1 - back(seg(t, -.3 + i * .05, .25 + i * .05))) * 5 : 0) + Math.sin(t * 1.6 + i) * .05; g.visible = solo < 0 || solo === i; g.scale.setScalar(solo === i ? 1.9 : 1.72); });
    if (t > yam && t < score) men[Y].position.x = TEAM[Y].at[0] + Math.sin(t * 55) * .09 * seg(t, yam, score); else men[Y].position.x = TEAM[Y].at[0];
    if (solo >= 0) { const [x, z] = TEAM[solo].at; halo.position.set(x, 2.8, z - 3); alarm.position.set(x, 3, z - 5); } halo.material.opacity = solo >= 0 && solo !== Y ? .5 : t > T("yam", "You") && solo === Y ? .7 : 0; alarm.material.opacity = solo === Y && t > name && t < T("yam", "You") ? .45 + .3 * Math.sin(t * 8) : 0;
    fly(cam, t, path); shake(cam, t, score, .25); s.focus(solo >= 0 ? TEAM[solo].at[0] : 0, 0, solo >= 0 ? TEAM[solo].at[1] : 0);
  }
  function duel(f, t, i, from, flip, to, twin = true) {
    const x = TEAM[i], a = seg(t, from - .05, from + .25) * (1 - seg(t, to - .5, to - .3)), k = seg(t, flip, flip + .35); if (!a) return;
    f.shade(0, 800, .8 * a, 0); f.text(x.p, 290, 345, { size: 58, max: 420, alpha: a, color: "#C3CADB" }); f.text(M(x.v), 290, 470, { size: 128, alpha: a, max: 430 });
    if (k > 0 && twin) { f.text("→", W / 2, 455, { size: 80, alpha: a * k, color: C.orange }); f.text(x.q, 790, 345, { size: 58, max: 420, alpha: a * k, color: C.peach }); f.text(M(x.w), 790, 470, { size: 128, alpha: a, color: C.orange, scale: back(k), max: 430 }); gauge(f, x.m, seg(t, flip + .25, flip + .95), a, C.orange); }
  }
  function gauge(f, m, k, a, color) { if (!k || !a) return; const g = f.g; g.save(); g.globalAlpha = a; g.fillStyle = "rgba(255,255,255,.18)"; g.beginPath(); g.roundRect(150, 545, 780, 30, 15); g.fill(); g.fillStyle = color; g.beginPath(); g.roundRect(150, 545, 7.8 * m * out(k), 30, 15); g.fill(); g.restore(); f.text(`Style match: ${(m * out(k)).toFixed(0)} out of 100`, W / 2, 640, { size: 48, alpha: a }); }
  function flat(f, t) {
    if (t < rule) { const k = ease(seg(t, wave, wave + 1.1)); f.shade(0, 720, .85, 0); f.text(k < .5 ? "Barcelona’s eleven" : "Their statistical twins", W / 2, 345, { size: 66, color: "#DCE4FF" }); f.text(`€${Math.round(lerp(A, B, k))}M`, W / 2, 545, { size: 220, color: k > .5 ? C.orange : C.white, scale: 1 + .1 * Math.sin(k * Math.PI) }); }
    else if (t < duels[0].from - .2) { f.shade(0, 760, .8, 0); f.text("Statistical twin =", W / 2, 320, { size: 58, color: "#DCE4FF" }); [["Same position", "position"], ["Same style", "style"], ["Under €20M", "under"]].forEach(([s, w], i) => f.pill(s, W / 2, 415 + i * 112, { size: 58, k: seg(t, T("rule", w) - .1, T("rule", w) + .2), bg: i === 2 ? C.orange : C.blue, color: i === 2 ? C.night : C.white })); }
    duels.forEach((d) => t > d.from - .1 && t < d.to && duel(f, t, d.i, d.from, d.flip, d.to));
    if (t > tw && t < ask - .3) { const x = TEAM[Y]; f.shade(0, 760, .85, 0); if (t < yam) f.title([["One player"], ["broke it", C.red]], 380, seg(t, tw, tw + .35), { size: 124 }); else if (t < T("yam", "You")) { f.text("Best match we found", W / 2, 345, { size: 58, color: "#DCE4FF" }); const k = seg(t, yam, score); f.text(t < score - .05 ? String(Math.floor(40 + Math.abs(Math.sin(t * 23)) * 45)) : "76", W / 2, 530, { size: 210, color: t < score - .05 ? "#8B93A9" : C.red }); if (t > score) f.text("out of 100, the worst in the team", W / 2, 625, { size: 48 }); } else f.title([["You can’t copy"], ["Lamine Yamal", C.orange]], 390, seg(t, T("yam", "You") + .9, T("yam", "You") + 1.3), { size: 112 }); }
    if (t > ask - .2 && t < cta) { f.shade(0, 760, .85, 0); f.text("The €131M twins finish…", W / 2, 345, { size: 62, color: "#DCE4FF" }); f.pill("Top four?", 300, 460, { size: 62, k: seg(t, T("ask", "Top"), T("ask", "Top") + .25), bg: C.blue }); f.pill("Bottom half?", 745, 460, { size: 62, k: seg(t, T("ask", "bottom"), T("ask", "bottom") + .25), bg: C.orange, color: C.night }); }
    if (t < cta + .1) f.captions(t); f.label(); if (t < cta) f.flash(t, score, "229,56,59"); f.flash(t, wave + .1, "255,170,90", .35); f.endCard(t, cta + .05, "Build your own twin team");
  }
  return { scene: s, cam, update, flat, cover: wave - .35, sfx: [[0, "whoosh"], ...men.map((_, i) => [wave + i * .09, "pop", i * 2]), [wave + 1.1, "boom"], ...["position", "style", "under"].map((w) => [T("rule", w), "tick"]), ...duels.flatMap((d) => [[d.from - .3, "whoosh"], [d.flip, "thud"], [d.flip + .3, "rise"]]), [tw - .2, "whoosh"], [name, "down"], ...[...Array(10)].map((_, i) => [yam + .1 + i * (score - yam - .2) / 10, "tick"]), [score, "boom"], [T("yam", "You"), "whoosh"], [ask, "whoosh"], [T("ask", "Top"), "tick"], [T("ask", "bottom"), "tick"], [cta + .05, "sting"]] };
}
