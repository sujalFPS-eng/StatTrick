/* Higher or lower on price: three questions with a countdown to answer in.
   data: cards [{name, full, club, shirt, price} x4], up [is the next one higher? x3]. */
import { arena, camera, shirt, KITS, sign, flare, confetti, fly, shake, seg, ease, out, back, lerp, clamp, C, W } from "../lib/stage.js";
import { kitOf, SHIRT, short } from "../lib/kits.js";
export function make(T, { cards, up }) {
  const s = arena({ fog: [55, 150] }), cam = camera(38), paper = confetti(), X = (i) => i * 4.15, Y = 4, glow = flare(15, C.orange, 0), men = cards.map((c, i) => { const m = shirt(kitOf(c.club), SHIRT(c.name), c.shirt), p = sign(c.price, { size: 1, bg: i ? C.orange : "#fff", color: C.night }), q = sign("?", { size: 1.05, bg: C.blue }); s.add(m, p, q); return { m, p, q }; }); s.add(glow, paper);
  const q = [T("q0"), T("q1"), T("q2"), T("q3")], a = [T.or("q0", cards[0].price.replace(/\D/g, "").slice(0, 3)), T("a1"), T("a2"), T("a3")], ask = T("ask"), cta = T("cta"), wait = [0, 1, 2, 3].map((i) => (i ? T.end(`q${i}`) : 0));
  const L = Y - .1, all = (x, z) => [[X(1.5) + x, Y + 3, z], [X(1.5), Y, 0]], pair = (i, z) => [[X(i - .5) + .5, Y + .9, z], [X(i - .5), L, 0]], path = [[0, ...all(-2, 45)], [q[0] - .1, ...all(0, 42)], [q[0] + .5, [X(0) + .5, Y + .5, 16], [X(0), Y - .4, 0]], [q[1] - .2, [X(0) + .3, Y + .5, 15.5], [X(0), Y - .4, 0]], ...[1, 2, 3].flatMap((i) => [[q[i] + .5, ...pair(i, 21)], [(i < 3 ? q[i + 1] : ask) - .25, ...pair(i, 20)]]), [ask + .8, ...all(0, 43)], [cta + 4, ...all(1, 42)]];
  function update(t) {
    const now = t > ask ? -1 : a.filter((x, i) => i && t >= x).length;
    men.forEach(({ m, p, q: k }, i) => { const r = a[i], open = t >= r, y = Y + Math.sin(t * 1.5 + i) * .06 + (1 - back(seg(t, -.35 + i * .08, .2 + i * .08))) * 5; m.position.set(X(i), y, 0); m.scale.setScalar(1.85); m.rotation.y = Math.sin(t * .8 + i) * .18 + (i && open ? Math.PI * 2 * ease(seg(t, r, r + .6)) : 0); p.position.set(X(i), Y - 2.42, .9); k.position.set(X(i), Y - 2.42, .9); p.visible = open; k.visible = !open; p.scale.setScalar(Math.max(back(seg(t, r, r + .3)), .001)); k.scale.setScalar(1 + .08 * Math.sin(t * 6)); });
    glow.position.set(X(Math.max(now, 0)), Y, -3); glow.material.opacity = now > 0 ? .6 : 0; paper.run(t, a[3] + .1, X(3), Y + 2, 2, 6); fly(cam, t, path); [1, 2, 3].forEach((i) => shake(cam, t, a[i], .2, .3)); s.focus(cam.position.x, 2, 0);
  }
  function flat(f, t) {
    f.shade(0, 760, .88, 0); const i = t >= ask ? 4 : q.filter((x) => t >= x - .05).length - 1;
    if (i < 0) f.title([["Higher"], ["or lower?", C.orange]], 410, seg(t, -.4, .2), { size: 150 });
    else if (i === 0) { f.text(cards[0].full, W / 2, 390, { size: 92, max: 860, scale: back(seg(t, q[0] - .05, q[0] + .2)) }); f.text(cards[0].price, W / 2, 540, { size: 150, color: C.orange, scale: back(seg(t, a[0], a[0] + .25)) }); }
    else if (i < 4) {
      const open = t >= a[i], c = cards[i]; f.pill(i === 3 ? "Last one" : `Question ${i}`, W / 2, 330, { size: 44, k: seg(t, q[i] - .05, q[i] + .2), bg: i === 3 ? C.orange : C.blue, color: i === 3 ? C.night : C.white }); f.text(c.full, W / 2, 455, { size: 92, max: 860, scale: back(seg(t, q[i], q[i] + .25)) });
      if (!open) { f.pill("▲ Higher", 325, 580, { size: 60, k: seg(t, q[i] + .4, q[i] + .65), bg: C.blue }); f.pill("▼ Lower", 755, 580, { size: 60, k: seg(t, q[i] + .5, q[i] + .75), bg: C.blue }); const k = seg(t, wait[i], a[i]); if (t > wait[i]) { const g = f.g; g.lineWidth = 22; g.lineCap = "round"; g.strokeStyle = "rgba(255,255,255,.2)"; g.beginPath(); g.arc(W / 2, 1180, 92, 0, 7); g.stroke(); g.strokeStyle = C.orange; g.beginPath(); g.arc(W / 2, 1180, 92, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * (1 - k)); g.stroke(); f.text(String(Math.max(1, Math.ceil(3 * (1 - k)))), W / 2, 1218, { size: 110 }); } }
      else { f.text(up[i - 1] ? "▲ Higher" : "▼ Lower", W / 2, 600, { size: 130, color: C.orange, scale: back(seg(t, a[i], a[i] + .25)) }); }
    } else if (t < cta) f.title([["How many"], ["did you get?", C.orange]], 410, seg(t, ask, ask + .4), { size: 124 });
    if (t < cta + .1) f.captions(t, 1455); f.label(); f.flash(t, a[3], "255,170,90", .5); f.endCard(t, cta + .05, "Play the full game free");
  }
  return { scene: s, cam, update, flat, cover: .8, sfx: [[0, "whoosh"], [q[0], "whoosh"], [a[0], "thud"], ...[1, 2, 3].flatMap((i) => [[q[i], "whoosh"], ...[0, 1, 2].map((k) => [wait[i] + k * (a[i] - wait[i]) / 3, "tick"]), [a[i], i === 3 ? "boom" : "thud"]]), [a[3] + .1, "crowd"], [ask, "whoosh"], [cta + .05, "sting"]] };
}
