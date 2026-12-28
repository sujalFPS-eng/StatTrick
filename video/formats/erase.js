/* The league table with one man's goals taken away: his balls burst, his club slides down the wall.
   data: name, club, shirt, goals, side, league, before and after [[club, points] in order], was, now (places), had, has (points). */
import { THREE, arena, camera, shirt, ball, sign, flare, fly, shake, seg, ease, out, back, lerp, clamp, rnd, C, W } from "../lib/stage.js";
import { kitOf, SHIRT } from "../lib/kits.js";
export function make(T, { name, club, shirt: number, goals, side, league, before, after, was, now, had, has }) {
  const s = arena({ pitch: false, fog: [70, 190] }), cam = camera(38), N = before.length, STEP = 1.42, WALL = -14, y = (place) => 1.4 + (N - place) * STEP, stays = was === now;
  const wide = 8.2, row = (own) => new THREE.Mesh(new THREE.BoxGeometry(wide, STEP * .86, .7), new THREE.MeshStandardMaterial({ color: own ? C.orange : "#1D2C6E", roughness: .5, emissive: own ? C.orange : "#1D2C6E", emissiveIntensity: own ? .3 : .25 }));
  const rows = before.map(([c, p], i) => { const own = c === side, g = new THREE.Group(), end = after.findIndex((q) => q[0] === c), ink = own ? C.night : "#fff", put = (m, x, left) => { const w = m.geometry.parameters.width; if (left && w > 5.4) m.scale.setScalar(5.4 / w); m.position.set(left ? x + Math.min(w, 5.4) / 2 : x, 0, .37); g.add(m); return m; };
    g.add(row(own)); put(sign(c, { size: .98, color: ink }), -3.75, true); const a = put(sign(String(p), { size: 1.05, color: ink }), 3.1), b = put(sign(String(after[end][1]), { size: 1.05, color: ink }), 3.1); s.add(g); return { g, a, b, own, from: i + 1, to: end + 1 }; });
  const ranks = before.map((_, i) => { const m = sign(String(i + 1), { size: .95, color: "#AFC0FF" }); m.position.set(-wide / 2 - .8, y(i + 1), WALL + .3); s.add(m); return m; });
  const man = shirt(kitOf(club), SHIRT(name), number), halo = flare(17, C.orange, .5), beam = flare(15, C.orange, 0), cols = 6, balls = [...Array(goals)].map(() => ball("orange", .8)); s.add(man, halo, beam, ...balls);
  const gone = T.or("hook", "deleted"), len = T.end("hook"), top = T("now"), rule = T("rule"), cost = T("cost"), land = T("land"), twist = T("twist"), ask = T("ask"), cta = T("cta"), drop = T.or("cost", `${has}`), start = stays ? drop : land + .15, finish = stays ? land + .5 : Math.max(start + 1.6, T.or("land", "to ") + .5), pop = (i) => gone + .15 + (len - gone) * .85 * i / goals;
  const home = (i) => { const r = Math.floor(i / cols), inRow = Math.min(cols, goals - r * cols); return [(i % cols - (inRow - 1) / 2) * .92, 2.75 - r * .92, 1.6]; };
  const slide = (t) => ease(seg(t, start, finish)), spot = (t) => lerp(was, now, slide(t));
  const near = (p, z = 25) => [[.8, y(p) + 1.6, WALL + z], [-.4, y(p) + .9, WALL]], all = (z) => [[-1.5, y(N / 2) + 5, WALL + z], [-.4, y(N / 2) + 4.4, WALL]];
  const path = [[0, [0, 5.6, 16.5], [0, 5.2, 0]], [len, [.6, 5.7, 17.5], [0, 5.2, 0]], [top + .7, ...near(was, 26)], [rule - .1, ...near(was, 25)], [rule + .9, ...all(62)], [cost - .1, ...all(59)], [cost + .6, ...near(was, 25)]];
  function update(t) {
    const show = t < top + .5; for (const m of [...ranks, ...rows.map((r) => r.g)]) m.visible = t > top; man.visible = halo.visible = show; man.position.set(0, 5.35 + Math.sin(t * 1.7) * .06, 0); man.scale.setScalar(1.85 * (1 - .9 * ease(seg(t, top, top + .5)))); man.rotation.y = Math.sin(t * .9) * .2; halo.position.set(0, 5.3, -3); halo.material.opacity = .5 * (1 - seg(t, top, top + .4));
    balls.forEach((b, i) => { const [x, yy, z] = home(i), d = t - pop(i), into = back(seg(t, -.35 + i * .012, .1 + i * .012)); b.visible = d < 1.1 && show; const fly_ = Math.max(d, 0), a = rnd(i) * 6.28; b.position.set(x + Math.cos(a) * fly_ * 9, yy + (d < 0 ? Math.sin(t * 3 + i) * .04 : fly_ * 6 - fly_ * fly_ * 16), z + fly_ * 4); b.scale.setScalar(Math.max(.8 * into * (1 - seg(d, .5, 1.1)), .001)); b.rotation.set(fly_ * 9, t * .7 + i, 0); });
    const at = spot(t); rows.forEach(({ g, a, b, own, from, to }) => { const passed = own ? at : from + clamp((at - was) - (from - was) + .5) * (to - from) * (from > was && from <= now || stays ? 1 : 0), place = own ? at : from !== to && t >= finish ? to : passed; g.position.set(0, y(place), WALL + (own ? .75 + .7 * Math.sin(Math.PI * slide(t)) : 0)); const flip = t > drop - .05; a.visible = !flip; b.visible = flip; if (own) { const k = 1 + .5 * (flip ? 1 - seg(t, drop, drop + .4) : 0); b.scale.setScalar(k); g.rotation.z = Math.sin(t * 22) * .012 * (slide(t) > 0 && slide(t) < 1 ? 1 : 0); } });
    beam.position.set(0, y(at), WALL - 1); beam.material.opacity = t > top ? .35 + .15 * Math.sin(t * 3) : 0;
    if (t < cost + .6) fly(cam, t, path); else { const k = ease(seg(t, twist, cta)), [p, l] = near(at, 25), [q, m] = near(at, 29); cam.position.set(...p.map((v, i) => lerp(v, q[i], k))); cam.lookAt(...l.map((v, i) => lerp(v, m[i], k))); }
    shake(cam, t, gone, .12, len - gone); shake(cam, t, finish, .4); s.focus(0, t < top ? 3 : y(at) - 2, t < top ? 0 : WALL);
  }
  const nth = (n) => `${n}${n % 100 > 10 && n % 100 < 14 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
  function flat(f, t) {
    f.shade(0, 720, .9, 0); if (t > cost) f.shade(0, 760, 1.4 * seg(t, cost, cost + .4), 0);
    if (t < top) { const left = goals - [...Array(goals).keys()].filter((i) => t >= pop(i)).length; f.title([[`${name}: ${goals} goals`], ["Deleted.", C.orange]], 370, seg(t, -.4, .2), { size: 112 }); if (t > gone) f.pill(`${left} left`, W / 2, 580, { size: 54, k: seg(t, gone, gone + .2) }); }
    else if (t < rule) { f.text(`${side} are ${nth(was)}`, W / 2, 420, { size: 118, max: 880, scale: back(seg(t, top, top + .25)) }); f.text(`${league}, ${had} points`, W / 2, 500, { size: 48, weight: 500, color: C.peach, alpha: seg(t, top + .3, top + .6) }); }
    else if (t < cost) f.title([["The table"], [`without ${name}`, C.orange]], 400, seg(t, rule, rule + .4), { size: 104 });
    else if (t < start) { f.text(`${t < drop ? had : has} points`, W / 2, 430, { size: 150, color: t < drop ? C.white : C.orange, scale: t < drop ? 1 : back(seg(t, drop, drop + .25)) }); f.pill(`−${had - has}`, W / 2, 560, { size: 58, k: seg(t, cost + .2, cost + .45) }); }
    else if (t < ask) { f.text(stays ? "Still 1st" : nth(Math.round(spot(t))), W / 2, 440, { size: 190, color: C.orange, scale: t > finish ? 1 + .3 * (1 - seg(t, finish, finish + .3)) : 1 }); f.text(stays ? `without his ${goals} goals` : `${side} without ${name}`, W / 2, 530, { size: 54, max: 860 }); }
    else if (t < cta) f.title(stays ? [["Champions"], ["without him?", C.orange]] : [["Who matters"], ["more?", C.orange]], 420, seg(t, ask, ask + .4), { size: 124 });
    if (t < cta + .1) f.captions(t); f.label(); f.flash(t, finish, "255,170,90", .45); f.endCard(t, cta + .05, "Look up your club’s main man");
  }
  return { scene: s, cam, update, flat, cover: 1.5, sfx: [[0, "whoosh"], ...balls.filter((_, i) => i % Math.ceil(goals / 8) === 0).map((_, i, q) => [pop(i * Math.ceil(goals / 8)), "pop", q.length - i]), [top, "whoosh"], [rule, "whoosh"], [cost, "whoosh"], [drop, "thud"], [start, stays ? "thud" : "down"], [finish, "boom"], ...(stays ? [[finish + .1, "crowd"]] : []), [twist, "whoosh"], [ask, "tick"], [cta + .05, "sting"]] };
}
