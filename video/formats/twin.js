/* A star and the cheap player who plays most like him.
   data: a and b {name, club, shirt, price}, match (0 to 100), times (how many of b one a would buy, 0 = don't say). */
import { arena, camera, shirt, KITS, flare, sign, balls, fly, shake, seg, ease, out, back, lerp, clamp, rnd, C, W } from "../lib/stage.js";
import { kitOf, SHIRT, short } from "../lib/kits.js";
export function make(T, { a, b, match, times }) {
  const s = arena({ fog: [50, 140] }), cam = camera(38), halo = flare(15, C.orange, .5), blue = flare(15, C.blue, .6), X = 2.05, Y = 4;
  const star = shirt(kitOf(a.club), SHIRT(a.name), a.shirt), ghost = shirt(KITS.ghost, "?", "?"), twin = shirt(kitOf(b.club), SHIRT(b.name), b.shirt), tagA = sign(a.price, { size: 1, bg: "#fff", color: C.night }), tagB = sign(b.price, { size: 1, bg: C.orange, color: C.night }), swarm = balls(times ? Math.min(times, 60) : 0, "orange");
  const squad = [...Array(Math.min(times, 24))].map(() => { const m = shirt(kitOf(b.club), "", b.shirt); s.add(m); return m; });
  s.add(blue, halo, star, ghost, twin, tagA, tagB);
  const rule = T("rule"), rev = T.or("reveal", b.full.split(" ")[0]), score = T("score"), num = T.or("score", String(match)), price = T("price"), but = T("but"), ask = T("ask"), cta = T("cta"), all = T.or("price", String(times));
  const L = Y - .1, path = [[0, [-X, Y + .3, 13], [-X, Y - .5, 0]], [1.5, [0, Y + .9, 20.5], [0, L, 0]], [rule, [.8, Y + 1, 20], [0, L, 0]], [rev - .5, [X - .4, Y + .5, 16.5], [X * .8, Y - .4, 0]], [rev + .5, [X + .7, Y + .4, 15.8], [X, Y - .4, 0]], [score, [0, Y + .9, 21], [0, L, 0]], [price, [0, Y + .9, 20], [0, L, 0]], ...(times ? [[all + .3, [0, 8, 29], [0, 5.6, 0]]] : []), [but, [1, times ? 8 : 5, times ? 28 : 20], [0, times ? 5.6 : L, 0]], [but + 1, [-1, Y + .9, 20.5], [0, L, 0]], [cta + 4, [1.4, Y + .9, 19.6], [0, L, 0]]];
  function update(t) {
    const r = seg(t, rev - .1, rev + .5), seen = t >= rev + .12, bob = Math.sin(t * 1.5) * .07; for (const [m, x, i] of [[star, -X, 0], [ghost, X, 1], [twin, X, 1]]) { m.position.set(x, Y + bob * (i ? -1 : 1) + (i ? 0 : (1 - back(seg(t, -.35, .2))) * 4), 0); m.scale.setScalar(1.85); m.rotation.y = Math.sin(t * .9 + i) * .2 + (i ? -.12 : .12); }
    const turn = t > rule && t < rev - .1 ? Math.sin((t - rule) * 2.4) * .5 : 0; ghost.rotation.y += turn; ghost.visible = !seen; twin.visible = seen; const spin = Math.PI * 4 * out(r); (seen ? twin : ghost).rotation.y += spin;
    tagA.position.set(-X, Y - 2.42, .9); tagB.position.set(X, Y - 2.42, .9); tagA.scale.setScalar(back(seg(t, .25, .55)) || .001); tagB.scale.setScalar(back(seg(t, 1, 1.3)) || .001);
    blue.position.set(-X, Y, -3); halo.position.set(X, Y, -3); halo.material.opacity = .35 + .4 * Math.sin(seg(t, rev, rev + .8) * Math.PI);
    squad.forEach((m, i) => { const n = squad.length, per = Math.min(n, 6), row = Math.floor(i / per), inRow = Math.min(per, n - row * per), at = all - .5 + i * Math.min(.08, 1.1 / n), k = back(seg(t, at, at + .3)) * (1 - seg(t, but + .3, but + .8)); m.visible = k > 0; m.scale.setScalar(Math.max(.68 * k, .001)); m.position.set((i % per - (inRow - 1) / 2) * 1.6, 7.6 + row * 1.75, -.5); m.rotation.y = Math.sin(t * 2 + i) * .2; });
    fly(cam, t, path); shake(cam, t, rev + .12, .25); s.focus(0, 2, 0);
  }
  function flat(f, t) {
    if (t < rule) { const k = 1 - seg(t, rule - .2, rule); f.shade(0, 760, .85 * k, 0); f.title([[`${a.name}?`], [`Try ${b.price}`, C.orange]], 410, seg(t, -.4, .2), { size: 132 }); }
    else if (t < rev - .1) { f.shade(0, 700, .8, 0); f.title([["Who plays"], [`like ${a.name}?`, C.orange]], 390, seg(t, rule, rule + .4), { size: 104 }); }
    else if (t < score) { const k = seg(t, rev, rev + .3); f.shade(0, 700, .85, 0); f.text(b.full, W / 2, 400, { size: 104, max: 860, color: C.orange, scale: back(k) }); f.text(`${short(b.club)}  ·  ${b.price}`, W / 2, 490, { size: 60, alpha: seg(t, rev + .3, rev + .6) }); }
    else if (t < price) { const k = out(seg(t, score, Math.max(num, score + .7))), g = f.g; f.shade(0, 800, .85, 0); f.text(String(Math.round(match * k)), W / 2, 500, { size: 260, color: C.orange }); f.text("out of 100 for style", W / 2, 580, { size: 56 }); g.fillStyle = "rgba(255,255,255,.18)"; g.beginPath(); g.roundRect(150, 620, 780, 30, 15); g.fill(); g.fillStyle = C.orange; g.beginPath(); g.roundRect(150, 620, 7.8 * match * k, 30, 15); g.fill(); }
    else if (t < but) { const k = seg(t, price, price + .35); f.shade(0, times ? 560 : 740, .85, 0); f.title(times ? [[`1 ${a.name} = ${times} × ${b.name}`, C.white]] : [[a.price], [`or ${b.price}`, C.orange]], times ? 400 : 390, k, { size: times ? 92 : 124 }); }
    else if (t < cta) { f.shade(0, 700, .85, 0); f.title(t < ask ? [["Same style,"], ["not same quality", C.peach]] : [["Would you"], ["take him?", C.orange]], 390, seg(t, t < ask ? but : ask, (t < ask ? but : ask) + .4), { size: 108 }); }
    if (t < cta + .1) f.captions(t, 1455); f.label(); f.flash(t, rev + .1, "255,170,90", .45); f.endCard(t, cta + .05, "Find any player’s twin");
  }
  return { scene: s, cam, update, flat, cover: 1.6, sfx: [[0, "whoosh"], [.3, "thud"], [1, "tick"], [rule, "whoosh"], [rev - .3, "whoosh"], [rev + .12, "boom"], [score, "rise"], [Math.max(num, score + .7), "thud"], ...squad.map((_, i) => [all - .5 + i * Math.min(.08, 1.1 / squad.length), "pop", i]), [but, "down"], [ask, "whoosh"], [cta + .05, "sting"]] };
}
