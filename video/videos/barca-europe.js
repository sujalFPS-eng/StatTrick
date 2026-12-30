/* Can Barcelona win the Champions League? The rest of 2026/27 played 10,000 times on 30 December 2026, then once more with Arsenal's defence. */
import { THREE, arena, camera, shirt, flare, fly, shake, confetti, seg, ease, out, back, lerp, clamp, rnd, C, W, H } from "../lib/stage.js";
import { kitOf } from "../lib/kits.js";
export function make(T) {
  const s = arena({ pitch: false, fog: [60, 170] }), cam = camera(38), RED = "#FF4A52", GOLD = "#FFC83D", GREEN = "#3DDC97";
  s.key.castShadow = false;
  const metal = new THREE.MeshStandardMaterial({ color: "#F4B93A", metalness: .55, roughness: .28, emissive: "#8A5200", emissiveIntensity: .55 }), cup = new THREE.Group();
  const line = [[0, 0], [1.25, 0], [1.25, .35], [.95, .5], [.45, .8], [.28, 1.3], [.32, 1.8], [.75, 2.2], [1.25, 2.9], [1.5, 3.8], [1.62, 4.7], [1.72, 4.8], [1.55, 4.8], [1.4, 3.8], [0, 2.5]].map(([x, y]) => new THREE.Vector2(x, y));
  cup.add(new THREE.Mesh(new THREE.LatheGeometry(line, 64), metal)); for (const k of [-1, 1]) { const h = new THREE.Mesh(new THREE.TorusGeometry(.72, .11, 16, 40, Math.PI * 1.15), metal); h.position.set(k * 1.42, 3.75, 0); h.rotation.z = k > 0 ? -Math.PI * .58 : Math.PI * .43; cup.add(h); } s.add(cup);
  const man = shirt(kitOf("Barcelona"), "BARCELONA", "12"), halo = flare(17, GOLD, .5), party = confetti(200); s.add(man, halo, party.mesh ?? party);
  const [hook, exits, now_, attack, path, answer, why, whatif, madrid, cta] = ["hook", "exits", "now", "attack", "path", "answer", "why", "whatif", "madrid", "cta"].map((x) => T(x));
  const wait = T.or("hook", "12") - .15, ten = T.or("hook", "10,000") - .1, eleven = T.or("why", "11th") - .1, end = T.or("cta", "Look") - .05;
  const step = [["Quarter-finals", 72, T.or("path", "72") - .15], ["Semi-finals", 46, T.or("path", "46") - .15], ["The final", 27, T.or("path", "27") - .15], ["Champions", 15, T.or("answer", "15") - .15]], again = T.or("whatif", "34") - .15, twice = T.or("whatif", "double") - .2;
  const LOST = [["2018", "Roma", 3, "one night"], ["2019", "Liverpool", 4, "one night"], ["2020", "Bayern", 8, "one night"], ["2025", "Inter", 7, "two matches"]].map((r) => [...r, T.or("exits", { Roma: "Roma", Liverpool: "Liverpool", Bayern: "Bayern", Inter: "Inter" }[r[1]]) - .15, T.or("exits", String(r[2])) - .12]);
  const flatNow = (t) => t >= exits && t < madrid;
  const stops = [[0, [0, 4.2, 13.5], [0, 4, 0]], [wait, [.7, 4.3, 15], [0, 4, 0]], [ten, [0, 4.4, 14], [0, 4.1, 0]], [exits, [0, 4.4, 12], [0, 4.1, 0]], [madrid, [-1, 3.2, 14], [0, 3.6, 0]], [cta, [1, 4.4, 15.5], [0, 3.9, 0]], [end + 3, [0, 4.6, 17], [0, 4, 0]]];
  function update(t) {
    const hide = flatNow(t); s.children.forEach((o) => { if (!o.isLight) o.visible = !hide; }); if (hide) return; fly(cam, t, stops); shake(cam, t, 0, .15, .4); shake(cam, t, ten, .25, .4);
    const last = t >= madrid; man.visible = !last && t >= wait; man.position.set(0, 3.9 + Math.sin(t * 1.7) * .06, 1.2); man.scale.setScalar(1.75 * back(seg(t, wait, wait + .35))); man.rotation.y = Math.sin(t * .9) * .22 + ease(seg(t, ten, ten + .9)) * Math.PI * 2;
    cup.visible = last || t < wait; cup.scale.setScalar(.86); cup.position.set(0, 1.45 + Math.sin(t * 1.5) * .05, 0); cup.rotation.y = Math.sin(t * .8) * .5; halo.position.set(0, 4.2, -3); halo.material.opacity = .55; (party.mesh ?? party).visible = false; s.focus(0, 4, 0);
  }
  function backdrop(g, t) { const r = g.createRadialGradient(W / 2, 800, 0, W / 2, 800, 1250); r.addColorStop(0, "#1D3AB4"); r.addColorStop(.45, "#122466"); r.addColorStop(1, "#0A1022"); g.fillStyle = r; g.fillRect(0, 0, W, H); g.save(); g.strokeStyle = "rgba(143,164,245,.09)"; g.lineWidth = 3; for (let i = -12; i < 20; i++) { const a = i * 130 + (t * 26) % 130; g.beginPath(); g.moveTo(a, 0); g.lineTo(a - 700, H); g.stroke(); } g.restore(); }
  const box = (g, x, y, w, h, fill, edge) => { g.fillStyle = fill; g.beginPath(); g.roundRect(x, y, w, h, 24); g.fill(); if (edge) { g.strokeStyle = edge; g.lineWidth = 5; g.stroke(); } };
  function football(g, x, y, r, k = 1) { if (k <= 0) return; g.save(); g.translate(x, y); g.scale(k, k); g.fillStyle = "#F4F6FB"; g.beginPath(); g.arc(0, 0, r, 0, 7); g.fill(); g.fillStyle = C.night; g.beginPath(); for (let j = 0; j < 5; j++) { const q = -Math.PI / 2 + j * Math.PI * .4; g.lineTo(Math.cos(q) * r * .42, Math.sin(q) * r * .42); } g.fill(); for (let j = 0; j < 5; j++) { const q = -Math.PI / 2 + j * Math.PI * .4; g.beginPath(); g.arc(Math.cos(q) * r * .92, Math.sin(q) * r * .92, r * .2, 0, 7); g.save(); g.clip(); g.fillRect(-r, -r, 2 * r, 2 * r); g.restore(); } g.restore(); }
  function wall(f, t) {
    const g = f.g; f.title([["What keeps"], ["going wrong", RED]], 385, seg(t, exits, exits + .35), { size: 112 });
    LOST.forEach(([year, who, n, over, a, hit], i) => { const k = out(seg(t, a, a + .3)), y = 590 + i * 212; if (!k) return; g.save(); g.translate((1 - k) * 1100, 0); box(g, 70, y, 940, 190, "rgba(9,13,30,.82)", t > hit && t < hit + 1.2 ? RED : "rgba(143,164,245,.25)"); f.text(who, 110, y + 78, { size: 62, align: "left", max: 560 }); f.text(`${year}, ${over}`, 110, y + 148, { size: 36, align: "left", weight: 500, color: "#AFC0FF" }); const p = back(seg(t, hit, hit + .25)); if (p > 0) f.text(String(n), 935, y + 140, { size: 140, color: RED, scale: p }); for (let j = 0; j < n; j++) football(g, 500 + (j % 4) * 84, n > 4 ? y + 60 + Math.floor(j / 4) * 72 : y + 128, 28, back(seg(t, hit + j * .06, hit + .22 + j * .06))); g.restore(); });
  }
  const TABLE = [["Real Madrid", 18], ["Barcelona", 15], ["PSG", 14], ["Como", 13], ["Betis", 13]];
  function table(f, t) {
    const g = f.g; f.title([["This season"], ["looks better", GREEN]], 385, seg(t, now_, now_ + .35), { size: 112 });
    TABLE.forEach(([c, p], i) => { const k = out(seg(t, now_ + .15 + i * .07, now_ + .45 + i * .07)), me = i === 1, y = 640 + i * 118; if (!k) return; g.save(); g.globalAlpha = k; g.translate(0, (1 - k) * 60); box(g, 80, y, 920, 102, me ? C.orange : "rgba(9,13,30,.78)"); const ink = me ? C.night : "#fff", o = { shadow: false, color: ink }; f.text(String(i + 1), 135, y + 70, { size: 54, ...o }); f.text(c, 200, y + 70, { size: 56, align: "left", ...o }); f.text(`${p} pts`, 960, y + 70, { size: 50, align: "right", ...o }); g.restore(); });
    const w = T.or("now", "5") - .15; "WWLWWW".split("").forEach((r, i) => { const k = back(seg(t, w + i * .08, w + .22 + i * .08)); if (k <= 0) return; g.save(); g.translate(260 + i * 112, 1320); g.scale(k, k); g.fillStyle = r === "W" ? GREEN : RED; g.beginPath(); g.arc(0, 0, 44, 0, 7); g.fill(); f.text(r, 0, 18, { size: 50, color: C.night, shadow: false }); g.restore(); });
  }
  /** 36 bars, best first, Barcelona's in orange. */
  function league(f, t, a, me, rows, title, color, at) {
    const g = f.g, w = 900 / 36; f.title(title, 385, seg(t, a, a + .35), { size: 112 });
    rows.forEach((v, i) => { const k = back(seg(t, a + .15 + i * .02, a + .5 + i * .02)), h = 620 * v * k, own = i === me && t > at; g.save(); g.fillStyle = own ? color : "rgba(143,164,245,.42)"; if (own) { g.shadowColor = color; g.shadowBlur = 40; } g.beginPath(); g.roundRect(90 + i * w, 1330 - h, w * .72, Math.max(h, 2), 5); g.fill(); g.restore(); });
    const k = back(seg(t, at, at + .3)), x = 90 + me * w + w * .36; if (k > 0) { f.text(`${me + 1}${me ? "th" : "st"}`, clamp(x, 200, 880), 1330 - 620 * rows[me] - 95, { size: 130, color, scale: k }); f.text("Barcelona", clamp(x, 230, 860), 1330 - 620 * rows[me] - 38, { size: 46, scale: k }); } f.text("All 36 clubs, best to worst", W / 2, 1400, { size: 36, weight: 500, color: "#AFC0FF" });
  }
  const ATT = [1.0, 0.94, 0.86, 0.86, 0.82, 0.8, 0.76, 0.76, 0.71, 0.7, 0.69, 0.68, 0.67, 0.66, 0.65, 0.64, 0.62, 0.62, 0.62, 0.62, 0.59, 0.59, 0.59, 0.59, 0.56, 0.54, 0.54, 0.51, 0.49, 0.48, 0.47, 0.45, 0.42, 0.41, 0.37, 0.24], DEF = [1.0, 0.74, 0.72, 0.71, 0.71, 0.7, 0.7, 0.69, 0.67, 0.67, 0.65, 0.64, 0.63, 0.63, 0.62, 0.61, 0.61, 0.58, 0.55, 0.53, 0.53, 0.51, 0.51, 0.5, 0.5, 0.49, 0.48, 0.48, 0.45, 0.41, 0.4, 0.39, 0.39, 0.37, 0.33, 0.28];          // each club against the best one, from the same model that plays the matches
  function jersey(g, X, Y, w, color, edge) { const u = w / 10; g.beginPath(); [[-2, -5], [-5, -3.2], [-3.9, -.6], [-2.8, -1.2], [-2.8, 5], [2.8, 5], [2.8, -1.2], [3.9, -.6], [5, -3.2], [2, -5], [0, -3.9]].forEach(([a, b]) => g.lineTo(X + a * u, Y + b * u)); g.closePath(); g.fillStyle = color; g.fill(); if (edge) { g.strokeStyle = edge; g.lineWidth = 3; g.stroke(); } }
  const order = [...Array(100).keys()].sort((a, b) => rnd(a, 11) - rnd(b, 11)), rank = order.reduce((o, v, i) => ((o[v] = i), o), []);
  function hundred(f, t, start, n, word, color, hit) {
    const g = f.g; f.text(String(Math.round(n)), W / 2, 460, { size: 230, color, scale: 1 + .25 * (1 - seg(t, hit, hit + .35)) * (t >= hit) }); f.text(word, W / 2, 550, { size: 58, max: 920 });
    for (let i = 0; i < 100; i++) { const a = back(seg(t, start + (i % 10 + Math.floor(i / 10)) * .015, start + .25 + (i % 10 + Math.floor(i / 10)) * .015)), on = rank[i] < n; if (a > 0) jersey(g, W / 2 + (i % 10 - 4.5) * 84, 650 + Math.floor(i / 10) * 79, 66 * a * (on ? 1.1 : .85), on ? color : "rgba(143,164,245,.18)", on ? "rgba(255,255,255,.85)" : null); }
  }
  function flat(f, t) {
    const g = f.g;
    if (flatNow(t)) {
      backdrop(g, t);
      if (t < now_) wall(f, t); else if (t < attack) table(f, t); else if (t < path) league(f, t, attack, 0, ATT, [["The best"], ["attack", C.orange]], C.orange, T.or("attack", "best") - .1);
      else if (t < why) { const i = step.filter((q) => t >= q[2]).length - 1; if (i < 0) hundred(f, t, path, 100, "seasons", "#8FA4F5", path); else { const from = i ? step[i - 1][1] : 100; hundred(f, t, path, lerp(from, step[i][1], ease(seg(t, step[i][2], step[i][2] + .4))), step[i][0], i === 3 ? GOLD : C.orange, step[i][2] + .3); } if (i === 3) f.pill("Arsenal: 18", 860, 400, { size: 46, k: seg(t, T.or("answer", "Arsenal") - .1, T.or("answer", "Arsenal") + .15) }); }
      else if (t < whatif) league(f, t, why, 10, DEF, [["What stops"], ["them?", RED]], RED, eleven);
      else { const done = t >= again; if (!done) { f.title([["Barcelona with"], ["Arsenal’s defence", GOLD]], 400, seg(t, whatif, whatif + .35), { size: 104 }); g.save(); hundred2(g, t); g.restore(); } else { hundred(f, t, 0, lerp(15, 34, ease(seg(t, again, again + .6))), "Champions, with Arsenal’s defence", GOLD, again + .5); f.pill("It was 15", 860, 400, { size: 46, bg: C.orange, color: C.night, k: seg(t, twice - .4, twice - .15) }); } }
    } else { f.shade(0, 720, .92, 0); f.shade(1200, 1920, 0, .85); }
    if (t < exits) { if (t < wait) f.title([["Barcelona"], ["still waiting", RED]], 380, seg(t, -.4, .1), { size: 128 }); else if (t < ten) f.title([["12 years"], ["of waiting", RED]], 380, seg(t, wait, wait + .3), { size: 132 }); else f.title([["We played it"], ["10,000 times", C.orange]], 380, seg(t, ten, ten + .3), { size: 132 }); }
    else if (t >= madrid && t < cta) { const w = T.or("madrid", "final") - .15; f.title(t < w ? [["Can they?"], ["Yes.", GREEN]] : [["The final is"], ["in Madrid", GOLD]], 380, t < w ? seg(t, madrid, madrid + .3) : seg(t, w, w + .3), { size: 132 }); if (t > w) f.pill("5 June 2027", W / 2, 620, { size: 50, k: seg(t, w + .4, w + .65) }); }
    else if (t >= cta && t < end) f.title([["Would you"], ["back them?", C.orange]], 400, seg(t, cta, cta + .3), { size: 132 });
    f.label(); if (t < end) f.captions(t, 1500); f.flash(t, ten, "255,170,90", .4, .3); f.flash(t, exits, "255,74,82", .4, .3); f.flash(t, step[3][2] + .3, "255,200,61", .35, .3); f.flash(t, again + .5, "255,200,61", .45, .35); f.endCard(t, end, "Look up your own club");
  }
  function hundred2(g, t) { for (let i = 0; i < 100; i++) { const on = rank[i] < 15; jersey(g, W / 2 + (i % 10 - 4.5) * 84, 650 + Math.floor(i / 10) * 79 + Math.sin(t * 9 + i) * 4, 66 * (on ? 1.1 : .85), on ? GOLD : "rgba(143,164,245,.18)", on ? "rgba(255,255,255,.85)" : null); } }
  return { scene: s, cam, update, flat, cover: 1.2, sfx: [[0, "boom"], [wait, "thud"], [ten, "whoosh"], [exits, "whoosh"], ...LOST.flatMap((r) => [[r[4], "whoosh"], [r[5], "thud"]]), [now_, "whoosh"], [attack, "rise"], [path, "whoosh"], ...step.slice(0, 3).map((q) => [q[2], "down"]), [step[3][2] + .3, "boom"], [why, "whoosh"], [eleven, "thud"], [whatif, "rise"], [again + .5, "boom"], [madrid, "whoosh"], [cta, "whoosh"], [end, "sting"]] };
}
