/* "Four stars, one has to go": the names stay on screen, are cleared one by one, and the answer comes last. */
import { THREE, arena, camera, shirt, flare, fly, shake, seg, ease, back, lerp, C, W, H } from "./stage.js";
import { kitOf } from "./kits.js";
import { backdrop, jersey, squad, KIT, RED, GREEN, GOLD } from "./parts.js";
/** o: club, kit, men [{id, name, no}], board {id: [x, y, label, name]}, goes {striker, loser}, hook, shock, safe, answer, end, title(t), show(f, t, id), wait {scene: [word the first number comes on, whose shirts fill the picture until then]}. */
export function four(T, o) {
  const s = arena({ pitch: false, fog: [60, 170] }), cam = camera(38); s.key.castShadow = false;
  const at = (b, w, d = .12) => T.or(b, w) - d, start = Object.fromEntries(["hook", "shock", "safe1", "safe2", "duel", "caseb", "casea", "catch", "real", "answer", "cta"].map((x) => [x, T(x)])), end = at("cta", "Compare", .05);
  const spots = [[-1.02, 4.72], [1.02, 4.72], [-1.02, 2.92], [1.02, 2.92]], meshes = o.men.map((m, i) => { const q = shirt(kitOf(o.club), m.name.toUpperCase(), m.no); q.scale.setScalar(.86); s.add(q); return q; }), halo = flare(17, C.orange, .5); s.add(halo);
  const four = at("hook", o.fourWord, .5), hit = at("shock", o.hitWord, -.15), bad = o.men.findIndex((m) => m.id === o.trouble), safe = { [o.safe[0]]: at("safe1", o.safeWord[0], .1), [o.safe[1]]: at("safe2", o.safeWord[1], .1) }, gone = at("answer", o.goneWord, .1), go = at("answer", "left", .7);
  const order = Object.keys(start), sceneOf = (t) => order.filter((x) => t >= start[x]).at(-1) ?? "hook", p = new THREE.Vector3();
  const stops = [[0, [0, 4.1, 11], [0, 3.95, 0]], [four, [0, 4.1, 11.5], [0, 3.95, 0]], [start.shock, [0, 4.1, 11.3], [0, 3.95, 0]], [hit + .3, [spots[bad][0] * .3, 4.1, 10.6], [spots[bad][0] * .15, 4, 0]], [start.safe1 + 1, [spots[bad][0] * .3, 4.1, 10.2], [spots[bad][0] * .15, 4, 0]]];
  function update(t) {
    const hide = t >= start.safe1; s.children.forEach((x) => { if (!x.isLight) x.visible = !hide; }); if (hide) return; fly(cam, t, stops); shake(cam, t, 0, .15, .4); shake(cam, t, hit, .3, .45);
    meshes.forEach((m, i) => { const k = i === bad ? seg(t, hit, hit + .3) : 0; m.position.set(spots[i][0], spots[i][1] + Math.sin(t * 1.7 + i) * .05, i === bad ? seg(t, start.shock, start.shock + .4) * .5 : -seg(t, start.shock, start.shock + .4) * .4); m.rotation.y = Math.sin(t * .9 + i) * .16; m.rotation.z = Math.sin(k * Math.PI) * .2; m.scale.setScalar(.86 * (1 + .12 * Math.sin(Math.PI * seg(t, four + i * .09, four + .3 + i * .09)))); m.material.color.setScalar(i !== bad ? lerp(1, .38, seg(t, start.shock, start.shock + .4)) : 1); }); halo.position.set(0, 4, -3); s.focus(0, 4, 0);
  }
  const cross = (g, x, y, r, k) => { if (k <= 0) return; g.save(); g.strokeStyle = RED; g.lineCap = "round"; g.lineWidth = r * .3; g.shadowColor = "rgba(0,0,0,.6)"; g.shadowBlur = 20; const a = Math.min(1, k * 2), b = Math.max(0, k * 2 - 1); g.beginPath(); g.moveTo(x - r, y - r); g.lineTo(x - r + 2 * r * a, y - r + 2 * r * a); if (b) { g.moveTo(x + r, y - r); g.lineTo(x + r - 2 * r * b, y - r + 2 * r * b); } g.stroke(); g.restore(); };
  function strip(f, t) {
    const g = f.g, X = (i) => W / 2 + (i - 1.5) * 232, Y = 672; o.men.forEach((m, i) => {
      const ok = safe[m.id] ? seg(t, safe[m.id], safe[m.id] + .3) : 0, out = m.id === o.loser ? seg(t, gone, gone + .35) : 0, k = back(seg(t, start.safe1 + i * .06, start.safe1 + .3 + i * .06)), live = !safe[m.id] && t >= start.duel; if (k <= 0) return;
      g.save(); g.globalAlpha = ok >= 1 && t >= start.duel ? .42 : 1; g.fillStyle = "rgba(9,13,30,.72)"; g.beginPath(); g.roundRect(X(i) - 108, Y - 112, 216, 258, 26); g.fill(); g.lineWidth = 6; g.strokeStyle = out ? RED : ok ? GREEN : live ? GOLD : "rgba(143,164,245,.3)"; g.stroke(); jersey(g, X(i), Y - 6, 172 * k, o.kit, m.no); g.restore(); f.text(m.name, X(i), Y + 126, { size: 36, max: 200, alpha: ok >= 1 && t >= start.duel ? .5 : 1 });
      if (ok) { g.save(); g.translate(X(i) + 78, Y - 88); g.scale(back(ok), back(ok)); g.fillStyle = GREEN; g.beginPath(); g.arc(0, 0, 36, 0, 7); g.fill(); g.strokeStyle = C.night; g.lineWidth = 10; g.lineCap = g.lineJoin = "round"; g.beginPath(); g.moveTo(-15, 1); g.lineTo(-4, 13); g.lineTo(16, -12); g.stroke(); g.restore(); } cross(g, X(i), Y - 6, 70, out); });
  }
  function board(f, t) {
    const k = ease(seg(t, go, go + .8)), off = ease(seg(t, gone, gone + .7)), mid = t >= start.answer, l = o.board[o.loser], st = o.board[o.striker], names = Object.fromEntries(o.men.map((m) => [m.id, m.name]));
    const b = squad(f, t, start[mid ? "answer" : "duel"], o.board, o.kit, (id) => id === o.striker ? { p: mid ? [lerp(st[0], 11, k), lerp(st[1], 38, k)] : [-2, 36], name: names[id], ring: GOLD } : id === o.loser ? { p: mid ? [10 - off * 13, 37 - off * 17 - (1 - off) * k * 9] : [20, 36], name: names[id], ring: off ? RED : GOLD, color: off > .5 ? "#4B557A" : o.kit[0], ink: off > .5 ? "#C3CADB" : o.kit[2] } : {}, { top: 885, bottom: 1385, width: 980 });
    if (mid) { if (t > go && k < 1) b.arrow([[st[0], st[1]], [22, 48], [12, 40]], ease(seg(t, go - .1, go + .5)), { color: GOLD }); b.man([34, 45.5], { color: C.orange, ink: C.night, label: "9", name: "Haaland", size: 52, glow: 1, k: seg(t, go, go + .3) }); } else f.text("?", b.at(9, 36)[0], b.at(9, 36)[1] + 40, { size: 130, color: C.orange, scale: back(seg(t, start.duel + .8, start.duel + 1.1)) });
  }
  function flat(f, t) {
    const g = f.g, now = sceneOf(t), a = start[now];
    if (t < start.safe1) { f.shade(0, 560, .95, 0); f.shade(1250, H, 0, .85); if (now === "shock") { p.copy(meshes[bad].position).project(cam); cross(g, (p.x + 1) / 2 * W, (1 - p.y) / 2 * H, 125, seg(t, hit, hit + .3)); } f.title(...o.open(t, now, hit), now === "hook" ? seg(t, -.4, .1) : seg(t, a, a + .3), { size: 108 }); }
    else { backdrop(g, t); f.title(o.title(t, now, start, gone), 350, seg(t, now === "answer" && t >= gone ? gone : a, (now === "answer" && t >= gone ? gone : a) + .3), { size: 96 }); strip(f, t); if (now === "duel" || now === "answer") board(f, t); else { const [word, ...who] = o.wait[now] ?? [], till = word ? at(now, word) : a; if (t < till) who.forEach((w, i) => { const m = o.men.find((q) => q.id === w), k = back(seg(t, a + i * .15, a + .3 + i * .15)), x = W / 2 + (i - (who.length - 1) / 2) * 440; if (k > 0) jersey(g, x, 1105 + Math.sin(t * 2 + i) * 8, (who.length > 1 ? 370 : 440) * k, m ? o.kit : KIT.city, m ? m.no : "9"); }); else o.show(f, t, now, a, at); } }
    f.label(); const left = 4 - Object.values(safe).filter((x) => t >= x).length; if (t < gone && t >= four) { const last = Math.max(four, ...Object.values(safe).filter((x) => t >= x)); f.pill(`${left} left`, 860, 240, { size: 46, bg: left < 4 ? C.orange : C.blue, color: left < 4 ? C.night : "#fff", k: seg(t, last, last + .3) }); }
    if (t < end) f.captions(t, 1505); f.flash(t, hit, "255,74,82", .4, .3); f.flash(t, gone, "255,74,82", .4, .3); f.endCard(t, end, "Compare any 2 players");
  }
  const sfx = [[0, "boom"], [four, "rise"], [start.shock, "whoosh"], [hit, "boom"], ...order.slice(2).map((x) => [start[x], "whoosh"]), ...Object.values(safe).map((x) => [x, "thud"]), [go, "whoosh"], [gone, "boom"], [end, "sting"], ...(o.sounds?.(at) ?? [])].sort((x, y) => x[0] - y[0]);
  return { scene: s, cam, update, flat, cover: o.cover ?? 2, sfx };
}
