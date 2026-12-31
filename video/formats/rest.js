/* The rest of a club's season played ten thousand times: matches flicker past, seasons rain into the place they ended in, then one hundred shirts and the match that matters most.
   data: club, side, league, now (place), size (clubs), matches (left in the league), goal down | title | four, of (in 100), best, worst, often (places), points, share [per place], games [[club, home | away] still to play], key {foe, home, month, win, lose}. */
import { THREE, arena, camera, shirt, ball, sign, flare, fly, shake, seg, ease, out, back, lerp, clamp, rnd, C, W, H } from "../lib/stage.js";
import { kitOf } from "../lib/kits.js";
export function make(T, d) {
  const s = arena({ pitch: false, fog: [60, 170] }), cam = camera(38), N = d.size, GAP = .56, x = (p) => (p - (N + 1) / 2) * GAP, RED = "#FF4A52", GREEN = "#3DDC97", bad = d.goal === "down", HOT = bad ? RED : GREEN;
  const inside = (p) => (bad ? p > N - 3 : d.goal === "title" ? p === 1 : p <= 4), top = Math.max(...d.share), tall = (p) => Math.max(.05, 6.2 * d.share[p - 1] / top);
  s.key.castShadow = false;
  const bars = d.share.map((_, i) => { const p = i + 1, m = new THREE.Mesh(new THREE.BoxGeometry(GAP * .82, 1, .7), new THREE.MeshStandardMaterial({ color: inside(p) ? HOT : "#4C6BFF", emissive: inside(p) ? HOT : "#4C6BFF", emissiveIntensity: .28, roughness: .4 })); s.add(m); return m; });
  const nums = d.share.map((_, i) => { const m = sign(String(i + 1), { size: .4, color: inside(i + 1) ? HOT : "#C4D2FF" }); m.position.set(x(i + 1), .28, 1.1); s.add(m); return m; });
  const man = shirt(kitOf(d.side), d.club.toUpperCase(), String(d.now)), halo = flare(17, C.orange, .5), beam = flare(3.4, C.orange, 0); s.add(man, halo, beam);
  const bag = d.share.flatMap((v, i) => Array(Math.round(v * 90)).fill(i + 1)), rain = [...Array(54)].map((_, i) => { const m = ball("orange", .24); s.add(m); return [m, bag[Math.floor(rnd(i, 7) * bag.length)], rnd(i, 9)]; });
  const ten = T.or("hook", "10,000") - .1, how = T("how"), best = T("best"), dream = T.or("best", "finish") - .1, dark = T.or("best", "nightmare") - .15, often = T("often"), pts = T.or("often", "normal") - .1, answer = T("answer"), num = T.or("answer", String(d.of)) - .15, key = T("key"), foe = T.or("key", d.key.foe.split(" ")[0]) - .3, win = T.or("key", "win") - .1, lose = T.or("key", "lose") - .1, cta = T("cta"), end = T.or("cta", "Look") - .05;
  const flatNow = (t) => (t >= how && t < best) || (t >= key && t < cta), grow = (t) => ease(seg(t, best - .1, often));
  const look = (p, z) => [[x(p) * .8, 3.6, z], [x(p) * .8, 2.7, 0]], all = (z) => [[0, 4.1, z], [0, 3.2, 0]];
  const path = [[0, [0, 5.9, 14], [0, 5.6, 0]], [ten, [.8, 5.9, 15.5], [0, 5.6, 0]], [how, [0, 5.8, 19], [0, 5.4, 0]], [best, ...all(33)], [often - .1, ...all(31)], [often + .8, ...look(d.often, 28.5)], [key - .1, ...look(d.often, 26.5)], [cta, ...all(34)], [end, ...all(31)]];
  function update(t) {
    const hide = flatNow(t); s.children.forEach((o) => { if (!o.isLight) o.visible = !hide; }); if (hide) return;
    const chart = t >= best, g = grow(t); fly(cam, t, path); shake(cam, t, 0, .15, .4); shake(cam, t, ten, .3, .4);
    man.visible = halo.visible = !chart; man.position.set(0, 5.1 + Math.sin(t * 1.7) * .07, 0); man.scale.setScalar(2.1); man.rotation.y = Math.sin(t * .9) * .25 + ease(seg(t, ten, ten + .9)) * Math.PI * 2; halo.position.set(0, 5.2, -3);
    bars.forEach((m, i) => { const p = i + 1, h = Math.max(.05, tall(p) * clamp(g * (1.05 + .25 * rnd(i, 4)))), hit = (t > often && t < key && p === d.often) || (t < often && ((t > dream && t < dark && p === d.best) || (t > dark && p === d.worst))); m.visible = chart; m.scale.set(1, h, 1); m.position.set(x(p), .55 + h / 2, 0); m.material.emissiveIntensity = hit ? .75 + .2 * Math.sin(t * 6) : .28; m.material.opacity = 1; });
    nums.forEach((m) => { m.visible = chart; });
    rain.forEach(([m, p, off]) => { const u = ((t * .85 + off) % 1), floor = .55 + bars[p - 1].scale.y; m.visible = chart && t < often + .3; m.position.set(x(p) + (off - .5) * .12, lerp(17, floor, u * u), .1); m.rotation.set(t * 5 + off * 6, off * 9, 0); });
    const p = t > often ? d.often : t > dark ? d.worst : d.best; beam.visible = chart && t > dream; beam.position.set(x(p), .7 + bars[p - 1].scale.y, .6); beam.material.opacity = .8; s.focus(0, 4, 0);
  }
  const nth = (n) => `${n}${n % 100 > 10 && n % 100 < 14 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
  function backdrop(g, t) { const r = g.createRadialGradient(W / 2, 800, 0, W / 2, 800, 1250); r.addColorStop(0, "#1D3AB4"); r.addColorStop(.45, "#122466"); r.addColorStop(1, "#0A1022"); g.fillStyle = r; g.fillRect(0, 0, W, H); g.save(); g.strokeStyle = "rgba(143,164,245,.09)"; g.lineWidth = 3; for (let i = -12; i < 20; i++) { const a = i * 130 + (t * 26) % 130; g.beginPath(); g.moveTo(a, 0); g.lineTo(a - 700, H); g.stroke(); } g.restore(); }
  function jersey(g, X, Y, w, color, edge) { const u = w / 10; g.beginPath(); [[-2, -5], [-5, -3.2], [-3.9, -.6], [-2.8, -1.2], [-2.8, 5], [2.8, 5], [2.8, -1.2], [3.9, -.6], [5, -3.2], [2, -5], [0, -3.9]].forEach(([a, b]) => g.lineTo(X + a * u, Y + b * u)); g.closePath(); g.fillStyle = color; g.fill(); if (edge) { g.strokeStyle = edge; g.lineWidth = 3; g.stroke(); } }
  const goals = (n) => [0, 0, 1, 1, 1, 2, 2, 3, 0, 1, 2, 4][Math.floor(rnd(n, 5) * 12)], order = [...Array(100).keys()].sort((a, b) => rnd(a, 11) - rnd(b, 11)), rank = order.reduce((o, v, i) => ((o[v] = i), o), []);
  /** Match after match with a new score each season; the seasons go by faster and faster. */
  function seasons(f, t) {
    const g = f.g, k = seg(t, how, best - .3), done = Math.max(1, Math.round(10000 * k ** 3)), beat = Math.floor((t - how) * lerp(3, 12, k)), rows = d.games.slice(0, 9);
    f.text(done.toLocaleString("en-US"), W / 2, 455, { size: 170, color: C.orange }); f.text(done === 1 ? "season played" : "seasons played", W / 2, 525, { size: 46, color: "#DCE4FF" }); f.text("From every team’s chances and goals so far", W / 2, 1385, { size: 36, weight: 500, color: "#AFC0FF" });
    rows.forEach(([foe_, where], i) => { const y = 620 + i * 84, a = back(seg(t, how + .1 + i * .05, how + .4 + i * .05)); if (a <= 0) return; const us = goals(beat * 31 + i * 7), them = goals(beat * 17 + i * 13 + 3), col = us > them ? GREEN : us < them ? RED : "#C3CADB"; g.save(); g.globalAlpha = clamp(a); g.fillStyle = "rgba(9,13,30,.72)"; g.beginPath(); g.roundRect(100, y - 36, 880, 72, 18); g.fill(); g.fillStyle = col; g.beginPath(); g.roundRect(100, y - 36, 14, 72, [18, 0, 0, 18]); g.fill(); g.restore(); f.text(foe_, 145, y + 16, { size: 44, align: "left", max: 480, alpha: clamp(a), shadow: false }); f.text(where, 660, y + 14, { size: 34, weight: 500, color: "#AFC0FF", alpha: clamp(a), shadow: false }); f.text(`${us}–${them}`, 945, y + 17, { size: 50, align: "right", color: col, alpha: clamp(a), shadow: false }); });
  }
  function hundred(f, t) {
    const g = f.g, run = seg(t, num, num + .9), on = Math.round(d.of * ease(run)); f.text(String(on), W / 2, 440, { size: 210, color: t < num ? C.white : HOT, scale: 1 + .2 * (1 - seg(t, num + .8, num + 1.1)) * (t > num + .8) }); f.text(`of 100 seasons: ${{ down: "relegated", title: "champions", four: "top four" }[d.goal]}`, W / 2, 530, { size: 50, max: 900 });
    for (let i = 0; i < 100; i++) { const a = back(seg(t, answer + (i % 10 + Math.floor(i / 10)) * .02, answer + .3 + (i % 10 + Math.floor(i / 10)) * .02)), hit = rank[i] < on; if (a > 0) jersey(g, W / 2 + (i % 10 - 4.5) * 84, 640 + Math.floor(i / 10) * 79, 66 * a * (hit ? 1.1 : .92), hit ? HOT : "rgba(143,164,245,.3)", hit ? "#fff" : null); }
  }
  function decider(f, t) {
    const g = f.g, card = back(seg(t, foe, foe + .3)); f.title([["One match"], ["that matters", C.orange]], 380, seg(t, key, key + .3), { size: 116 });
    if (card > 0) { g.save(); g.translate(W / 2, 745); g.scale(card, card); g.fillStyle = "rgba(9,13,30,.9)"; g.strokeStyle = C.orange; g.lineWidth = 6; g.beginPath(); g.roundRect(-440, -120, 880, 240, 36); g.fill(); g.stroke(); f.text(d.key.home ? `${d.club} v ${d.key.foe}` : `${d.key.foe} v ${d.club}`, 0, 0, { size: 84, max: 800 }); f.text(`${d.key.home ? "At home" : "Away"}, ${d.key.month}`, 0, 74, { size: 46, weight: 500, color: "#AFC0FF" }); g.restore(); }
    const most = Math.max(d.key.win, d.key.lose, 1), label = { down: "Go down", title: "Win the league", four: "Top four" }[d.goal];
    [["If they win", d.key.win, win, bad ? GREEN : HOT], ["If they lose", d.key.lose, lose, bad ? RED : "#C3CADB"]].forEach(([word, v, a, col], i) => { const k = ease(seg(t, a, a + .7)), y = 980 + i * 200; if (t < a - .1) return; f.text(word, 110, y, { size: 50, align: "left" }); g.fillStyle = "rgba(9,13,30,.7)"; g.beginPath(); g.roundRect(110, y + 24, 860, 88, 18); g.fill(); g.fillStyle = col; g.beginPath(); g.roundRect(110, y + 24, Math.max(20, 660 * v / most * k), 88, 18); g.fill(); f.text(`${Math.round(v * k)}%`, 950, y + 90, { size: 72, align: "right", color: col, shadow: false }); if (!i) f.text(label, 970, y, { size: 40, align: "right", color: "#DCE4FF" }); });
  }
  function flat(f, t) {
    if (flatNow(t)) { backdrop(f.g, t); (t < best ? seasons : t < answer ? decider : hundred)(f, t); }
    else { f.shade(0, 720, .92, 0); f.shade(1200, 1920, 0, .85); }
    if (t < how) { f.title(t < ten ? { down: [[d.club], ["going down?", RED]], title: [[d.club], ["champions?", GREEN]], four: [[d.club], ["top four?", GREEN]] }[d.goal] : [["We played it"], ["10,000 times", C.orange]], 400, t < ten ? seg(t, -.4, .1) : seg(t, ten, ten + .3), { size: 132 }); if (t < ten) f.pill(`${nth(d.now)} right now`, W / 2, 640, { size: 50, k: seg(t, .5, .8) }); }
    else if (t >= best && t < often) { const low = t > dark; f.text(low ? "Nightmare" : "Dream season", W / 2, 340, { size: 76, color: low ? RED : GREEN }); if (t > (low ? T.or("best", nth(d.worst)) - .1 : T.or("best", nth(d.best)) - .1)) f.text(nth(low ? d.worst : d.best), W / 2, 560, { size: 220, scale: back(seg(t, (low ? T.or("best", nth(d.worst)) : T.or("best", nth(d.best))) - .1, (low ? T.or("best", nth(d.worst)) : T.or("best", nth(d.best))) + .2)) }); }
    else if (t >= often && t < key) { f.text("Most likely", W / 2, 340, { size: 76, color: C.orange }); f.text(nth(d.often), W / 2, 560, { size: 220, scale: back(seg(t, often + .3, often + .6)) }); f.pill(`${d.points} points`, W / 2, 670, { size: 54, k: seg(t, pts, pts + .3) }); }
    else if (t >= cta && t < end) f.title([["What do"], ["you think?", C.orange]], 420, seg(t, cta, cta + .3), { size: 132 });
    if ((t >= best && t < key) || (t >= cta && t < end)) f.text("Final place", W / 2, 1360, { size: 38, weight: 500, color: "#C4D2FF" });
    f.label(); if (t < end) f.captions(t, 1500); f.flash(t, ten, "255,170,90", .4, .3); f.flash(t, key, "36,72,224", .5, .25); f.endCard(t, end, "Look up your own club");
  }
  return { scene: s, cam, update, flat, cover: 1.5, sfx: [[0, "boom"], [ten, "thud"], [how, "whoosh"], [how + .4, "rise"], [best, "whoosh"], [dark, "down"], [often, "whoosh"], [pts, "tick"], [answer, "whoosh"], [num + .8, bad ? "boom" : "thud"], [key, "whoosh"], [foe, "thud"], [win, "tick"], [lose, "tick"], [cta, "whoosh"], [end, "sting"]] };
}
