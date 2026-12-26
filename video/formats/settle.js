/* Two names people argue about, five rounds. Whoever wins a round climbs a step.
   data: a and b {name, club, shirt}, rounds [[label, a's number, b's number] x5]. */
import { THREE, arena, camera, shirt, flare, confetti, fly, shake, seg, ease, out, back, lerp, clamp, C, W } from "../lib/stage.js";
import { kitOf, SHIRT } from "../lib/kits.js";
export function make(T, { a, b, rounds }) {
  const s = arena({ fog: [55, 150] }), cam = camera(38), paper = confetti(), X = 2.05, wide = ![2, 3].includes(rounds.filter((r) => r[1] > r[2]).length), STEP = wide ? .85 : 1.5, men = [a, b].map((p) => shirt(kitOf(p.club), SHIRT(p.name), p.shirt)), glow = [flare(14, C.orange, 0), flare(14, C.orange, 0)];
  const col = (c) => new THREE.MeshStandardMaterial({ color: c, roughness: .5, emissive: c, emissiveIntensity: .25 }), steps = [0, 1].map((i) => [...Array(6)].map((_, k) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, STEP * .94, 48), col(k % 2 ? C.blue : "#3E63FF")); m.position.x = i ? X : -X; m.castShadow = m.receiveShadow = true; s.add(m); return m; }));
  s.add(...men, ...glow, paper);
  const R = rounds.map((r, i) => { const id = `r${i + 1}`, from = T(id), len = T.end(id) - from; return { from, to: i < 4 ? T(`r${i + 2}`) : T("ask"), hit: from + len * (i === 4 ? .72 : .62), w: r[1] > r[2] ? 0 : 1, label: r[0], n: [r[1], r[2]] }; });
  const top = R.filter((r) => !r.w).length > 2 ? 0 : 1, rule = T("rule"), ask = T("ask"), cta = T("cta"), won = (i, t) => R.reduce((q, r) => q + (r.w === i ? back(seg(t, r.hit, r.hit + .4)) : 0), 0), count = (i, t) => R.filter((r) => r.w === i && t >= r.hit).length;
  function update(t) {
    const h = [won(0, t), won(1, t)];
    men.forEach((m, i) => { const x = i ? X : -X, base = .5 + STEP * (h[i] + .5); steps[i].forEach((q, k) => { q.position.y = base - STEP * (k + .5) + .02; }); m.position.set(x, base + 2 + Math.sin(t * 1.7 + i) * .05 + (1 - back(seg(t, -.35 + i * .15, .2 + i * .15))) * 6, 0); m.scale.setScalar(1.85); const r = R.find((q) => t >= q.hit && t < q.hit + .8 && q.w === i); m.rotation.y = (i ? -.14 : .14) + Math.sin(t * .9 + i) * .14 + (r ? Math.PI * 2 * ease(seg(t, r.hit, r.hit + .7)) : 0); glow[i].position.set(x, m.position.y, -3); const g = R.find((q) => t >= q.hit && t < q.to && q.w === i); glow[i].material.opacity = g ? .75 * (1 - seg(t, g.hit + .5, g.to) * .5) : t > ask && i === top ? .7 : .1; });
    const apart = Math.abs(h[0] - h[1]), y = 3 + STEP * ((h[0] + h[1]) / 2 + Math.max(0, apart - 1) / 2), sway = Math.sin(t * .5) * 1.3; cam.position.set(sway, y + 1.2, t < 1 ? lerp(16, 21, ease(seg(t, 0, 1))) : 21 + STEP * (h[0] + h[1]) * .22); cam.lookAt(0, y + .9, 0); paper.run(t, R[4].hit + .1, top ? X : -X, y + 2, 1, 6); for (const r of R) shake(cam, t, r.hit, .16, .3); s.focus(0, y - 1, 0);
  }
  const score = (f, t) => { f.pill(`${count(0, t)}`, 400, 720, { size: 62, bg: C.blue }); f.text("Rounds", W / 2, 738, { size: 38, weight: 500, color: "#C3CADB" }); f.pill(`${count(1, t)}`, 680, 720, { size: 62, bg: C.blue }); };
  function flat(f, t) {
    f.shade(0, 860, .88, 0);
    if (t < R[0].from - .1) f.title([[a.name], [`or ${b.name}?`, C.orange]], 430, seg(t, -.4, .2), { size: 138 }); 
    if (t > rule && t < R[0].from - .1) f.pill("5 rounds, league games only", W / 2, 680, { size: 50, k: seg(t, rule, rule + .3) });
    R.forEach((r, i) => { if (t < r.from - .1 || t >= r.to - .1) return; const k = seg(t, r.from - .1, r.from + .2), [l, per] = r.label.split(", "), n = seg(t, r.from + .25, r.hit), show = (v) => (per ? (v * out(n)).toFixed(1) : String(Math.round(v * out(n)))), done = t >= r.hit; f.text(l, W / 2, 360, { size: 84, max: 860, alpha: k, color: C.peach }); f.text(per ?? "this season", W / 2, 420, { size: 44, weight: 500, alpha: k, color: "#C3CADB" });
      r.n.forEach((v, j) => f.text(show(v), j ? 760 : 320, 610, { size: 190, max: 400, alpha: k * (done && r.w !== j ? .45 : 1), color: done && r.w === j ? C.orange : C.white, scale: done && r.w === j ? 1 + .25 * (1 - seg(t, r.hit, r.hit + .3)) : 1 })); score(f, t); });
    if (t >= ask - .1 && t < cta) f.title([[`${[a, b][top].name} wins ${R.filter((r) => r.w === top).length}-${R.filter((r) => r.w !== top).length}`, C.orange], ["Agree?"]], 420, seg(t, ask - .1, ask + .3), { size: 116 });
    if (t < cta + .1) f.captions(t); f.label(); f.flash(t, R[4].hit, "255,170,90", .5); f.endCard(t, cta + .05, "Compare any two players");
  }
  return { scene: s, cam, update, flat, cover: 1.1, sfx: [[0, "whoosh"], [.15, "thud"], [rule, "tick"], ...R.flatMap((r, i) => [[r.from - .1, "whoosh"], [r.hit, i === 4 ? "boom" : "thud"], [r.hit + .1, "pop", i * 2]]), [R[4].hit + .15, "crowd"], [ask, "whoosh"], [cta + .05, "sting"]] };
}
