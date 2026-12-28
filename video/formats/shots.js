/* Every shot a man has had, one ball each, at one goal. Then a man of his role with fewer shots and far more goals.
   data: a {name, club, shirt, shots, goals, worth}, b {name, club, shirt, shots, goals}. */
import { THREE, arena, camera, shirt, balls, sign, flare, confetti, fly, shake, seg, ease, back, lerp, clamp, rnd, C, W } from "../lib/stage.js";
import { kitOf, SHIRT } from "../lib/kits.js";
export function make(T, { a, b }) {
  const s = arena({ fog: [60, 170] }), cam = camera(38), GZ = -14, GW = 7.32, GH = 2.9, paper = confetti(), halo = flare(12, C.orange, 0), white = new THREE.MeshStandardMaterial({ color: "#fff", emissive: "#fff", emissiveIntensity: .35 });
  const bar = (w, h, x, y) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, .16), white); m.position.set(x, y, GZ); m.castShadow = true; s.add(m); }; bar(.16, GH, -GW / 2, GH / 2); bar(.16, GH, GW / 2, GH / 2); bar(GW + .16, .16, 0, GH);
  const pts = []; for (let i = 0; i <= 24; i++) { const x = -GW / 2 + i * GW / 24; pts.push(x, 0, GZ - 2.2, x, GH, GZ - 1.2, x, GH, GZ - 1.2, x, GH, GZ); } for (let j = 0; j <= 9; j++) { const y = j * GH / 9, z = GZ - 2.2 + j / 9; pts.push(-GW / 2, y, z, GW / 2, y, z); for (const e of [-1, 1]) pts.push(e * GW / 2, y, z, e * GW / 2, y, GZ); }
  const net = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(pts, 3)), new THREE.LineBasicMaterial({ color: "#DCE4FF", transparent: true, opacity: .4 })); s.add(net, paper, halo);
  const hook = T("hook"), rule = T("rule"), worth = T("worth"), but = T("but"), hot = T("hot"), mean = T("mean"), ask = T("ask"), cta = T("cta"), first = .35, stop = T("worth") - .1, go = but + .9, end = Math.max(T.or("hot", String(b.goals)) + .1, go + 2);
  /** Which shots go in: spread over the run, never the first. The last goal of the good one lands on his number. */
  const plan = (n, g, from, to, last) => { const inn = new Set([...Array(g).keys()].map((k) => (last ? n - 1 - Math.floor(k * (n - 1) / g) : Math.floor((k + 1) * n / (g + 1))))); return [...Array(n)].map((_, i) => ({ at: from + (to - from) * i / (n - 1), goal: inn.has(i) })); };
  const men = [{ p: a, run: plan(a.shots, a.goals, first, stop, false), x: -1.95 }, { p: b, run: plan(b.shots, b.goals, go, end, true), x: 1.95 }].map((o, k) => { const m = shirt(kitOf(o.p.club), SHIRT(o.p.name), o.p.shirt), dull = balls(o.p.shots, "white"), lit = balls(o.p.shots, "orange"), score = sign(`${o.p.goals} from ${o.p.shots}`, { size: .78, bg: k ? C.orange : "#fff", color: C.night }); s.add(m, dull, lit, score); return { ...o, m, dull, lit, score }; });
  const FLY = .55, count = (o, t) => o.run.filter((r) => t >= r.at + FLY).length, scored = (o, t) => o.run.filter((r) => r.goal && t >= r.at + FLY).length;
  function update(t) {
    men.forEach((o, k) => { const duel = ease(seg(t, mean, mean + .8)), on = k ? t > but - .3 : t < but - .1 || t > mean, solo = k ? back(seg(t, but, but + .35)) : 1 - ease(seg(t, but - .4, but - .1)), size = Math.max(lerp(1.6 * solo, 1.45, duel), .001); o.m.visible = on; o.m.position.set(lerp(0, o.x, duel), lerp(GH + 1.95, 5.5, duel) + Math.sin(t * 1.6 + k) * .04, lerp(GZ - .6, -8, duel)); o.m.scale.setScalar(size); o.m.rotation.y = Math.sin(t * .9 + k) * .15 + (k ? Math.PI * 2 * ease(seg(t, but, but + .6)) : 0);
      const pop = back(seg(t, mean + .5, mean + .8)); o.score.visible = pop > 0; o.score.scale.setScalar(Math.max(pop, .001)); o.score.position.set(o.x, 3.5, -7.4);
      o.run.forEach((r, i) => { const d = t - r.at, side = rnd(i, 7 + k) - .5, sx = side * 9, sz = 3 + rnd(i, 3 + k) * 2.5, hide = k ? t < but - .1 : t > but - .2; const lay = (m, ...v) => m.place(i, ...v); let x = sx, y = .3, z = sz, spin = 0, gold = false;
        if (d > 0) { const e = Math.min(d / FLY, 1), after = Math.max(d - FLY, 0), over = rnd(i, 11 + k) > .45, tx = r.goal ? (rnd(i, 5 + k) - .5) * 6 : over ? (rnd(i, 5) - .5) * 9 : (side > 0 ? 1 : -1) * (4.3 + rnd(i, 6) * 4), ty = r.goal ? .5 + rnd(i, 8) * 1.8 : over ? 3.6 + rnd(i, 8) * 3.5 : .4 + rnd(i, 9) * 2; x = lerp(sx, tx, e); y = lerp(.3, ty, e) + Math.sin(e * Math.PI) * .8; z = lerp(sz, r.goal ? GZ - 1.2 : GZ, e); spin = d * 14; if (after) { if (r.goal) { y = Math.max(.32, ty - 9 * after * after); gold = true; spin = FLY * 14; } else { x += (tx - sx) * after * 1.2; z -= after * 26; y = Math.max(.32, y - 6 * after * after); } } }
        const s_ = hide || (!r.goal && d > 3) ? 0 : .62 * (r.goal && gold ? 1.25 : 1); lay(o.dull, x, y, z, gold ? 0 : s_, spin); lay(o.lit, x, y, z, gold ? s_ : 0, spin); }); });
    const lastGoal = Math.max(0, ...men.flatMap((o) => o.run.filter((r) => r.goal && t >= r.at + FLY).map((r) => r.at + FLY))); halo.position.set(0, 1.6, GZ - 1.5); halo.material.opacity = lastGoal ? .9 * (1 - seg(t, lastGoal, lastGoal + .5)) : 0; paper.run(t, end + FLY, 0, 3, GZ + 2, 6);
    fly(cam, t, [[0, [2, 3.4, 14], [0, 3.5, GZ]], [rule, [1, 3.8, 16], [0, 3.5, GZ]], [worth, [-1.2, 4, 15.5], [0, 3.5, GZ]], [but - .1, [-1.8, 3.8, 14.5], [0, 3.5, GZ]], [but + .7, [-1.8, 3.4, 14], [0, 3.5, GZ]], [end + .3, [1, 3.6, 15], [0, 3.5, GZ]], [mean, [.6, 3.6, 14.5], [0, 3.5, GZ]], [mean + .8, [0, 4.6, 13], [0, 5.1, -8]], [cta + 4, [.6, 4.8, 14], [0, 5.1, -8]]]); shake(cam, t, end + FLY, .3); s.focus(0, 1, t > mean ? -3 : -4);
  }
  function flat(f, t) {
    f.shade(0, 760, .9, 0);
    const tally = (o, k) => { f.text(o.p.name, W / 2, 330, { size: 76, max: 860, scale: back(k) }); f.text(String(count(o, t)), 330, 535, { size: 180, alpha: k }); f.text("shots", 330, 600, { size: 50, weight: 500, alpha: k, color: "#C3CADB" }); const g = scored(o, t); f.text(String(g), 750, 535, { size: 180, alpha: k, color: C.orange }); f.text(g === 1 ? "goal" : "goals", 750, 600, { size: 50, weight: 500, alpha: k, color: "#C3CADB" }); };
    if (t < rule - .1) f.title([[`${a.shots} shots`], [a.goals ? `${a.goals} ${a.goals === 1 ? "goal" : "goals"}` : "0 goals", C.orange]], 400, seg(t, -.4, .2), { size: 158 });
    else if (t < worth) tally(men[0], seg(t, rule, rule + .3));
    else if (t < but - .1) { f.text(`Should be about ${a.worth}`, W / 2, 400, { size: 96, max: 880, scale: back(seg(t, worth, worth + .3)) }); f.text(`He has ${a.goals}`, W / 2, 530, { size: 120, color: C.orange, scale: back(seg(t, worth + .9, worth + 1.2)) }); }
    else if (t < mean) tally(men[1], seg(t, but, but + .3));
    else if (t < ask) f.title([["This usually"], ["evens out", C.orange]], 410, seg(t, mean, mean + .4), { size: 124 });
    else if (t < cta) f.title([[a.name], [`or ${b.name}?`, C.orange]], 410, seg(t, ask, ask + .4), { size: 130 });
    if (t < cta + .1) f.captions(t, 1480); f.label(); f.flash(t, end + FLY, "255,170,90", .5); f.endCard(t, cta + .05, "See who’s due a goal");
  }
  const kicks = (o, n) => o.run.filter((_, i) => i % Math.ceil(o.run.length / n) === 0).map((r) => [r.at, "kick"]);
  return { scene: s, cam, update, flat, cover: 1.5, sfx: [[0, "whoosh"], ...kicks(men[0], 14), ...men[0].run.filter((r) => r.goal).map((r) => [r.at + FLY, "thud"]), [worth, "whoosh"], [worth + .9, "thud"], [but, "whoosh"], ...kicks(men[1], 10), ...men[1].run.filter((r) => r.goal).slice(0, -1).map((r, i) => [r.at + FLY, "pop", i]), [end + FLY, "boom"], [end + FLY + .1, "crowd"], [mean, "whoosh"], [ask, "tick"], [cta + .05, "sting"]] };
}
