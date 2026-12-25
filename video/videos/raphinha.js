/* One man against 20 clubs. A goal is a football; a total is a tower of them. League goals on 25 Dec 2026 (FotMob). */
import { THREE, arena, camera, balls, sign, flare, fly, shake, seg, ease, out, back, lerp, clamp, rnd, C, W } from "../lib/stage.js";
export const CLUBS = [["Sunderland", 14], ["Fulham", 15], ["Coventry", 17], ["Spurs", 17], ["Forest", 17], ["Everton", 18], ["Ipswich", 18], ["Man United", 21], ["Leeds", 22], ["Hull", 22], ["Bournemouth", 22], ["Palace", 22], ["Liverpool", 23], ["Newcastle", 25], ["Arsenal", 28], ["Brentford", 29], ["Aston Villa", 29], ["Chelsea", 30], ["Man City", 32], ["Brighton", 32]];
const GOALS = 24, CHANCES = 18, STEP = 3.1, LIV = 12, TOTAL = CLUBS.reduce((a, c) => a + c[1], 0), xOf = (i) => (i - LIV) * STEP;

export function make(T) {
  const s = arena({ pitch: false, fog: [55, 150] }), cam = camera(38), them = balls(TOTAL, "white"), him = balls(60, "orange"), cold = balls(CHANCES, "blue"); s.add(them, him, cold);
  const ring = new THREE.Mesh(new THREE.CylinderGeometry(1.05, 1.15, .3, 48), new THREE.MeshStandardMaterial({ color: C.orange, emissive: C.orange, emissiveIntensity: .5 })); ring.position.y = .02; s.add(ring);
  const beam = flare(9, C.orange, .55); s.add(beam);
  const plates = CLUBS.map(([n, g], i) => { const a = sign(n, { size: .66 }), b = sign(String(g), { size: 1.9 }); a.position.set(xOf(i), g + 3.05, .2); s.add(a, b); return [a, b]; });
  const marks = [30, 35, 40].map((n) => { const g = new THREE.Group(), l = new THREE.Mesh(new THREE.BoxGeometry(5, .09, .09), new THREE.MeshBasicMaterial({ color: C.orange, toneMapped: false })), q = sign(`${n}?`, { size: 2.6 }); q.position.set(3.6, 0, .3); g.add(l, q); g.position.y = n; s.add(g); return g; });

  const drop0 = .02, last = T("hook", "24") + .28;                                       // the 24th ball lands as the number is said
  const landing = (i) => (i === GOALS - 1 ? last : drop0 + (T("hook", "24") - .75 - drop0) * (i / (GOALS - 1)) ** .85 + .35);
  const stops = [["line", "Fulham", 1], ["line", "Spurs", 3], ["line", "Manchester", 7]].map(([a, b, i]) => [T(a, b), i]);
  const c0 = T("count"), cn = T("count", "13"), falls = CLUBS.map((c, i) => (i > LIV ? 1e9 : [1, 3, 7].includes(i) ? stops.find((x) => x[1] === i)[0] + 1.05 : cn - .75 + i * .085));
  const tw = T("twist"), split = T("twist", "18"), extra = T("twist", "24."), mean = T("mean"), ask = T("ask"), cta = T("cta"), am = T("oneman");
  /** Where his tower stands: beside Liverpool, then it slides along the row, then alone. */
  const his = (t) => { let x = xOf(LIV) + 1.6, z = 0; if (t > am) { x = lerp(x, xOf(-1) + 1.55, ease(seg(t, am + .2, am + 1.9))); z = lerp(0, 3.2, ease(seg(t, am + .2, am + 1.2))); } stops.forEach(([a, i], k) => { x = lerp(x, xOf(i) + 1.55, ease(seg(t, a - .5, a + .15))); }); if (t > c0) x = lerp(x, xOf(9.4), ease(seg(t, c0 + .4, c0 + 1))); if (t > tw - .4) { x = lerp(x, xOf(6), 1); z = lerp(3.2, 26, ease(seg(t, tw - .4, tw + .5))); } return [x, z]; };

  function update(t) {
    const [hx, hz] = his(t); ring.position.set(hx, .02, hz); let n = 0;
    CLUBS.forEach(([, g], i) => {
      const rise = i === LIV ? 1 : ease(seg(t, am + .1 + Math.abs(i - LIV) * .06, am + 1 + Math.abs(i - LIV) * .06)), f = falls[i], d = t - f, gone = t > tw + .4;
      for (let k = 0; k < g; k++, n++) {
        if (gone) { them.place(n, 0, -99, 0, 0); continue; }
        let x = xOf(i), y = .8 + k - (1 - rise) * 34, z = 0, spin = 0;
        if (d > 0) { const v = [(rnd(n) - .5) * 9, 2 + rnd(n, 2) * 5, -2 - rnd(n, 3) * 9]; x += v[0] * d; z += v[2] * d; spin = d * 6; let q = y + v[1] * d - 13 * d * d; if (q < .5) { const hit = (v[1] + Math.sqrt(v[1] ** 2 + 52 * (y - .5))) / 26, e = d - hit; q = .5 + Math.max(0, 3.2 * e - 13 * e * e) * (e < .25 ? 1 : 0); } y = q; }
        them.place(n, x, y, z, 1, spin);
      }
      const [a, b] = plates[i]; b.position.set(xOf(i), g + 1.9, .2); for (const m of [a, b]) { m.visible = !gone && rise > .6 && t > am + .4; m.material.opacity = seg(t, am + .4, am + 1.2) * (d > 0 ? 1 - seg(d, 0, .35) * .75 : 1); } if (d > .5 || (t > c0 && i <= LIV)) a.visible = b.visible = false;
    });
    const gap = ease(seg(t, extra - .15, extra + .5)) * 1.6, col = seg(t, split - .5, split + .3);
    for (let i = 0; i < 60; i++) {
      if (i >= GOALS) { const w = t < ask ? 0 : seg(t, ask + (i - GOALS) * .11, ask + .3 + (i - GOALS) * .11); him.place(i, hx, .8 + i + gap, hz, i < 44 ? .94 * back(w) : 0, 0); continue; }
      const l = landing(i), d = l - t, y = .8 + i; let yy = y + (d > 0 ? 13 * d * d + 3 * d : 0), sc = 1; if (d < 0 && d > -.22) sc = 1 + .16 * Math.sin((d / -.22) * Math.PI);
      const blue = i < CHANCES && col * CHANCES > i; if (i >= CHANCES) yy += gap;
      const bob = i >= CHANCES && t > extra ? Math.sin(t * 3 + i * .5) * .05 : 0;
      him.place(i, hx, d > .9 ? -99 : yy + bob, hz, blue ? 0 : sc, d > 0 ? d * 7 : 0); if (i < CHANCES) cold.place(i, hx, blue ? y : -99, hz, blue ? 1 + .15 * Math.sin(clamp((col * CHANCES - i) / 3) * Math.PI) : 0);
    }
    marks.forEach((m, i) => { const at = [T("ask", "30"), T("ask", "35"), T("ask", "40")][i], k = back(seg(t, at, at + .25)); m.visible = k > 0 && t < cta + .4; m.scale.setScalar(Math.max(k, .001)); m.position.set(hx, .3 + [30, 35, 40][i] + gap, hz + .2); });
    const done = [...Array(GOALS).keys()].filter((i) => landing(i) <= t).length, top = .8 + done; beam.position.set(hx, t < am ? top : 24, hz - 1); beam.material.opacity = t < tw ? .5 : .25;

    if (t < am + .15) { const k = seg(t, 0, last), y = lerp(3.5, 23.2, ease(k)); cam.position.set(xOf(LIV) + lerp(5.4, 1.4, k), y + lerp(-1.6, 1.6, k), lerp(8.2, 11.5, k)); cam.lookAt(xOf(LIV) + .8, y + lerp(1.6, -.6, k), 0); }
    else if (t < c0) { const f = hx + .1, k = ease(seg(t, am + .15, am + 1.8)); cam.position.set(lerp(xOf(LIV) + 1.4, f + 3, k), lerp(24.8, 16.5, k), lerp(11.5, 49, k)); cam.lookAt(lerp(xOf(LIV) + .8, f - .3, k), lerp(22.6, 18.4, k), 0); }
    else if (t < tw) fly(cam, t, [[c0, [xOf(7) + 4.6, 16.5, 49], [xOf(7) + 1.3, 18.4, 0]], [c0 + 1.3, [xOf(12.4), 27, 100], [xOf(14.1), 27, 0]], [tw, [xOf(12.8), 26.6, 95], [xOf(14.1), 26.6, 0]]]);
    else { const x = xOf(6), z = 26; fly(cam, t, [[tw, [x - 8, 20, z + 34], [x, 12, z]], [tw + .8, [x - 3.6, 15, z + 41], [x - 3, 14.6, z]], [extra, [x - 3.4, 15.5, z + 39], [x - 2.7, 14.6, z]], [mean + .6, [x + 3.4, 25, z + 19], [x, 24.3, z]], [ask, [x - 4.5, 26, z + 18], [x, 24.5, z]], [ask + 1.6, [x - .8, 36, z + 40], [x + 1.4, 35, z]], [cta + 4, [x - .8, 38, z + 41], [x + 1.4, 36.5, z]]]); }
    shake(cam, t, last, .4); s.focus(cam.position.x * .3 + hx * .7, t < am ? clamp(top - 4, 4, 30) : 8, hz);
    return { done };
  }
  function flat(f, t, st) {
    if (t < am + .1) { f.shade(0, 760, .9, 0); const g = 1 - seg(t, am - .2, am + .1); f.text("LIVERPOOL", 300, 395, { size: 62, alpha: g, color: "#DCE4FF" }); f.text("23", 300, 555, { size: 180, alpha: g }); f.text("RAPHINHA", 740, 395, { size: 62, alpha: g, color: C.peach }); const p = t > last ? 1 + .35 * (1 - seg(t, last, last + .35)) : 1; f.text(String(st.done), 740, 555, { size: 180, alpha: g, color: C.orange, scale: p }); f.text("league goals this season", W / 2, 630, { size: 44, alpha: g, weight: 500, color: "#C3CADB" }); }
    if (t > am + .3 && t < c0) f.title([["One man", C.orange], "vs the Premier League"], 350, seg(t, am + .3, am + .8) * (1 - seg(t, stops[0][0] - .3, stops[0][0])), { size: 84 });
    for (const [a, i] of stops) f.pill(`${CLUBS[i][0]}: ${CLUBS[i][1]}`, W / 2, 420, { k: seg(t, a, a + .25), alpha: 1 - seg(t, (stops.find((q) => q[0] > a) ?? [c0])[0] - .35, (stops.find((q) => q[0] > a) ?? [c0])[0] - .2), size: 62, bg: C.blue });
    if (t > cn - .8 && t < tw) { const n = falls.filter((x) => x <= t).length; f.text(`${n}`, 540, 480, { size: 260, color: C.orange }); f.text("of 20 clubs outscored", 540, 566, { size: 54 }); }
    if (t > split - .4 && t < mean) { const a = seg(t, split - .4, split) * (1 - seg(t, mean - .2, mean)); f.text("18", 290, 1000, { size: 190, color: C.sky, alpha: a }); f.text("what his", 290, 1065, { size: 44, alpha: a }); f.text("chances", 290, 1115, { size: 44, alpha: a }); f.text("were worth", 290, 1165, { size: 44, alpha: a }); }
    if (t > extra - .1 && t < mean) { const a = 1 - seg(t, mean - .2, mean); f.text("24", 290, 600, { size: 190, color: C.orange, alpha: a, scale: back(seg(t, extra - .1, extra + .2)) }); f.text("what he scored", 290, 665, { size: 44, alpha: a }); }
    if (t > mean && t < ask) { const a = 1 - seg(t, ask - .2, ask); if (a > 0) f.title([["+6 goals", C.orange], "more than his chances"], 390, seg(t, mean + .1, mean + .6) * a, { size: 92 }); f.text("Most in Europe’s top five leagues", W / 2, 580, { size: 46, weight: 500, alpha: seg(t, mean + .7, mean + 1) * a, color: "#DCE4FF" }); }
    if (t > ask && t < cta) f.pill("Where does he finish?", W / 2, 338, { k: seg(t, ask, ask + .3), size: 72, bg: C.blue });
    if (t < cta + .2) f.captions(t); f.label(); f.flash(t, last, "255,150,70"); f.endCard(t, cta + .3, "Any player against any club");
  }
  return { scene: s, cam, update, flat, cover: last + .5, sfx: [...Array(GOALS).keys()].map((i) => [landing(i), i === GOALS - 1 ? "boom" : "pop", i]).concat(falls.filter((x) => x < 1e8).map((x) => [x, "crash", 0]), [[am + .2, "whoosh"], [c0, "whoosh"], [tw - .3, "whoosh"], [extra, "rise"], [ask, "whoosh"], [T("ask", "30"), "tick"], [T("ask", "35"), "tick"], [T("ask", "40"), "tick"], [cta + .3, "sting"]]) };
}
const SAFE_X = 70;
