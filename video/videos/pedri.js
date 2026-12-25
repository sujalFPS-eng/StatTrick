/* What makes Pedri special. 2024-25 league season, Europe's top five leagues (FBref): loose balls recovered 254 (1st), tackles + interceptions 87 (161st),
   progressive passes 360 (2nd, Kimmich 362). The pitch scenes show the idea; they are not real positions. */
import { THREE, arena, camera, ball, shirt, KITS, sign, flare, fly, shake, seg, ease, out, back, lerp, clamp, rnd, C, W } from "../lib/stage.js";
const PLACE = 161, GAP = 2.3, RANK = [["Amiri", 207, -5.6], ["Fernandes", 213, -2.8], ["Pedri", 254, 0], ["Caicedo", 229, 2.8], ["Anderson", 207, 5.6]];
const arc = (a, b, h) => new THREE.QuadraticBezierCurve3(new THREE.Vector3(...a), new THREE.Vector3((a[0] + b[0]) / 2, h, (a[2] + b[2]) / 2), new THREE.Vector3(...b));
function trail(curve, color, r = .13) { const g = new THREE.TubeGeometry(curve, 48, r, 8), m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color, transparent: true, toneMapped: false })), n = g.index.count; m.show = (a, b) => { const i = Math.floor(clamp(a) * 48) * 48, j = Math.floor(clamp(b) * 48) * 48; g.setDrawRange(i, Math.max(0, j - i)); m.visible = j > i; }; m.n = n; return m; }

export function make(T) {
  const s = arena({ fog: [45, 130] }), cam = camera(40), him = shirt(KITS.barca, "PEDRI", "8"), halo = flare(13, C.orange, .5), b = ball("white", 1.1); s.add(him, halo, b);
  const G = {}; for (const k of ["hook", "rank", "queue", "race", "pass", "two", "ask"]) s.add((G[k] = new THREE.Group()));
  const tr = T("recov"), tn = T("names"), tw = T("twist"), rd = T("read"), ps = T("pass"), mn = T("mean"), ak = T("ask"), miss = T("hook", "missing"), end = T("ask", "StatTrick"), top = T("names", "Pedri");
  // passes fanning out
  const fan = [...Array(9)].map((_, i) => { const a = -2.75 + i * .295, d = 15 + rnd(i) * 9, m = trail(arc([0, 1.2, 0], [Math.cos(a) * d, .4, Math.sin(a) * d], 5 + rnd(i, 2) * 4), i % 3 ? C.sky : C.white, .1); G.hook.add(m); return m; });
  // who recovered most
  const bars = RANK.map(([n, v, x]) => { const o = n === "Pedri", m = new THREE.Mesh(new THREE.BoxGeometry(2.1, 1, 2.1).translate(0, .5, 0), new THREE.MeshStandardMaterial({ color: o ? C.orange : "#4C66C9", emissive: o ? C.orange : "#1A2F8A", emissiveIntensity: .35, roughness: .45 })), q = sign("?", { size: 2 }), l = sign(n, { size: .68 }), k = sign(String(v), { size: 1.5 }); m.position.x = x; m.castShadow = m.receiveShadow = true; G.rank.add(m, q, l, k); return { n, v, x, m, q, l, k, o }; });
  // the queue for tackles
  const crowd = new THREE.InstancedMesh(him.geometry, new THREE.MeshStandardMaterial({ color: "#5C6B99", roughness: .8 }), PLACE - 1), o = new THREE.Object3D(); crowd.castShadow = true; crowd.frustumCulled = false; const spot = (i) => [Math.sin(i * .16) * 3.4, 1.75, -i * GAP];
  for (let i = 0; i < PLACE - 1; i++) { o.position.set(...spot(i)); o.scale.setScalar(1.45); o.rotation.y = (rnd(i) - .5) * .4; o.updateMatrix(); crowd.setMatrixAt(i, o.matrix); } G.queue.add(crowd);
  // loose balls: he gets there first
  const foes = [0, 1].map(() => { const m = shirt(KITS.ghost); G.race.add(m); return m; }), pulse = new THREE.Mesh(new THREE.RingGeometry(.86, 1, 64), new THREE.MeshBasicMaterial({ color: C.orange, transparent: true, toneMapped: false })); pulse.rotation.x = -Math.PI / 2; G.race.add(pulse);
  const plays = [[[-8, 3], [-1, -2], [-12, -9], [9, -7], [5, 7]], [[9, -5], [3, 2], [12, 8], [-8, 9], [-4, -6]], [[-2, -11], [1, -1], [-9, -4], [10, 5], [3, 9]]];
  // passes up the pitch
  const ups = [...Array(12)].map((_, i) => { const x = (rnd(i, 5) - .5) * 40, z = -14 - rnd(i, 6) * 26, m = trail(arc([0, .6, 16], [x, .4, z], 1.2 + rnd(i, 7) * 6), i % 2 ? C.orange : C.peach, .16); G.pass.add(m); return m; });
  // two players in one
  const l = shirt(KITS.night, "PEDRI", "8"), r = shirt(KITS.orange, "PEDRI", "10"), sl = sign("The destroyer", { size: .66 }), sr = sign("The number 10", { size: .66, color: C.orange }); G.two.add(l, r, sl, sr);
  const who = [...Array(7)].map((_, i) => { const m = shirt([KITS.ghost, KITS.orange, KITS.dark][i % 3], "", "?"); G.ask.add(m); return m; });
  const race0 = rd - .1, each = (ps - rd) / 3;

  function update(t) {
    const on = { hook: t < tr, rank: t >= tr && t < tw, queue: t >= tw && t < rd, race: t >= rd && t < ps, pass: t >= ps && t < mn, two: t >= mn && t < ak, ask: t >= ak }; for (const k in G) G[k].visible = on[k];
    him.visible = b.visible = halo.visible = true; him.scale.setScalar(1.45); him.rotation.set(0, 0, 0); b.scale.setScalar(1.1);
    if (on.hook) {
      const pop = back(seg(t, -.25, .3)); him.position.set(0, 3.1 + Math.sin(t * 2) * .08, 0); him.scale.setScalar(2.9 * pop); him.rotation.y = lerp(-1.1, 0, out(seg(t, -.2, .9))) + Math.sin(t * 1.1) * .16; halo.position.set(0, 3.2, -3);
      const p0 = T("hook", "passing") - .75, fade = 1 - seg(t, miss, miss + .5); fan.forEach((m, i) => { m.show(0, seg(t, p0 + i * .07, p0 + .6 + i * .07)); m.material.opacity = fade; if (fade === 0) m.visible = false; });
      const k = ease(seg(t, miss, tr)); b.position.set(lerp(11, 3.6, k), .56, lerp(3, 6.5, k)); b.rotation.set(t * 5, 0, t * 4); b.visible = t > miss - .1; fly(cam, t, [[0, [-3.4, 4.6, 14.6], [0, 4.3, 0]], [miss, [2.6, 4.4, 17.5], [0, 4.2, 0]], [tr, [1.2, 2.5, 16.4], [.4, 3.5, 0]]]);
    } else if (on.rank) {
      for (const q of bars) { const h = q.v * .047 * ease(seg(t, tr + .1 + Math.abs(q.x) * .05, tr + (q.o ? 1.5 : 1.2) + Math.abs(q.x) * .05)) * (q.o ? lerp(.6, 1, back(seg(t, top - .05, top + .35))) : 1), at = q.n === "Caicedo" ? T("names", "Caicedo") : q.n === "Fernandes" ? T("names", "Bruno") : q.o ? top : T("names", "Pedri") + .6, known = t >= at; q.m.scale.y = Math.max(h, .01); q.q.position.set(q.x, h + 1.25, 0); q.q.visible = !known; q.k.position.set(q.x, h + (q.o ? 5.4 : 1.95), .2); q.k.visible = known; q.l.position.set(q.x, h + .75, .2); q.l.visible = known && !q.o; if (q.o) { him.position.set(0, h + 2.35, 0); him.scale.setScalar(1.75 * back(seg(t, top, top + .3)) || 1e-3); him.rotation.y = lerp(3.5, 0, out(seg(t, top, top + .8))); halo.position.set(0, h + 2, -2.5); halo.visible = known; } }
      b.visible = false; fly(cam, t, [[tr, [-8, 4, 30], [0, 8, 0]], [tn, [4, 8, 37], [0, 10, 0]], [top, [3, 9, 37], [0, 10.5, 0]], [tw, [0, 11, 40], [0, 11.5, 0]]]); shake(cam, t, top + .1, .3);
    } else if (on.queue) {
      const k = ease(seg(t, tw + .2, T("twist", "161") + .2)), i = k * (PLACE - 1), [px, , p0] = spot(PLACE - 1), pz = p0 - 9, z = -i * GAP; him.position.set(px, 2, pz); him.scale.setScalar(1.8); halo.position.set(px, 2.4, pz - 2.5); b.visible = false;
      cam.position.set(lerp(-5.6, px - .6, k) + Math.sin(k * 9.42) * 1.2, lerp(5.2, 3.2, k), z + lerp(13, 3, k) - 1.4 * seg(t, T("twist", "161"), rd)); cam.lookAt(lerp(0, px, k), lerp(3, 2.9, k), lerp(z - 6, pz, k));
    } else if (on.race) {
      const i = Math.min(2, Math.floor((t - rd) / each)), k = (t - rd - i * each) / each, [from, meet, me, f1, f2] = plays[i], e = clamp(k / .62), bx = lerp(from[0], meet[0], 1 - (1 - e) ** 2), bz = lerp(from[1], meet[1], 1 - (1 - e) ** 2), after = clamp((k - .62) / .38);
      b.position.set(bx + (k > .62 ? after * 4 : 0), .56, bz - after * 9 * (k > .62)); b.rotation.set(t * 6, 0, t * 5); const g = ease(clamp(k / .6)); him.position.set(lerp(me[0], meet[0], g), 2.4, lerp(me[1], meet[1] + .9, g)); him.scale.setScalar(2); him.rotation.set(-.5, 0, 0); halo.position.set(him.position.x, .5, him.position.z); foes.forEach((m, j) => { const f = [f1, f2][j], q = ease(clamp(k / .95)) * .66; m.position.set(lerp(f[0], meet[0], q), 2.1, lerp(f[1], meet[1], q)); m.scale.setScalar(1.75); m.rotation.x = -.5; });
      pulse.position.set(meet[0], .1, meet[1]); pulse.scale.setScalar(1 + after * 8); pulse.material.opacity = k > .6 ? 1 - after : 0; cam.position.set(2 + i * -1.5, 22 - i, 19); cam.lookAt(0, 1.5, -1);
    } else if (on.pass) {
      him.position.set(0, 2.3, 16); him.scale.setScalar(2); him.rotation.y = .2; halo.position.set(0, 2, 14); const d = (mn - ps - .6) / 12; ups.forEach((m, i) => { const a = ps + .45 + i * d, k = seg(t, a, a + .5); m.show(seg(t, a + .9, a + 1.6), k); }); const j = clamp(Math.floor((t - ps - .45) / d), 0, 11), k = seg(t, ps + .45 + j * d, ps + .95 + j * d), p = ups[j].geometry.parameters.path.getPoint(k); b.position.copy(p); b.position.y += .4;
      fly(cam, t, [[ps, [-7, 9, 33], [0, 4, 4]], [mn, [5, 15, 36], [0, 3, 0]]]);
    } else if (on.two) {
      const kl = back(seg(t, T("mean", "destroyer") - .1, T("mean", "destroyer") + .4)), kr = back(seg(t, T("mean", "10") - .1, T("mean", "10") + .4)), hop = t > T("mean", "two") ? Math.abs(Math.sin((t - T("mean", "two")) * 7)) * .7 * (1 - seg(t, T("mean", "two"), T("mean", "two") + 1)) : 0; b.visible = false;
      him.position.set(0, 3.6, 0); him.scale.setScalar(2.5 * (1 - .999 * Math.min(1, seg(t, T("mean", "10") - .1, T("mean", "10") + .25)))); halo.position.set(0, 3.4, -4); for (const [m, g, k, d] of [[l, sl, kl, -1], [r, sr, kr, 1]]) { m.visible = g.visible = k > 0; m.position.set(d * 2.2 * k, 3.6 + hop, .3); m.scale.setScalar(1.95 * Math.max(k, .01)); m.rotation.y = -d * .16 + Math.sin(t * 1.5) * .08; g.position.set(d * 2.2, 6.2 + hop, .6); }
      fly(cam, t, [[mn, [2, 4.5, 20], [0, 4.2, 0]], [ak, [-1.5, 4.8, 22], [0, 4.4, 0]]]);
    } else { who.forEach((m, i) => { const a = (i / 7) * 6.283 + t * .55; m.position.set(Math.sin(a) * 6.2, 3.2, Math.cos(a) * 6.2 - 2); m.rotation.y = Math.sin(a) * .4; m.scale.setScalar(1.9); }); him.position.set(0, 3.8, -2); him.scale.setScalar(1.6); b.visible = false; halo.position.set(0, 3.5, -5); cam.position.set(0, 7.5, 21); cam.lookAt(0, 4.4, 0); }
    s.focus(cam.position.x * .4, 2, on.queue ? cam.position.z - 14 : 0);
  }
  function flat(f, t) {
    if (t < miss) { f.title([["What makes"], ["Pedri", C.orange], ["so special?"]], 370, 1 - seg(t, miss - .25, miss), { size: 124 }); }
    else if (t < tr) { const k = seg(t, miss, miss + .3); f.text("The passing?", W / 2, 460, { size: 110, color: "#9AA6CC" }); f.g.fillStyle = C.orange; f.g.fillRect(190, 418, 700 * out(k), 16); }
    if (t > tr && t < tw) f.title([["Loose balls won back"], ["Europe’s top 5 leagues, 2024-25", "#C3CADB"]], 330, seg(t, tr, tr + .4), { size: 64 });
    if (t > tw && t < rd) { const k = ease(seg(t, tw + .2, T("twist", "161") + .2)), n = Math.max(1, Math.round(1 + k * (PLACE - 1))), th = n % 10 === 1 && n % 100 !== 11 ? "st" : n % 10 === 2 && n % 100 !== 12 ? "nd" : n % 10 === 3 && n % 100 !== 13 ? "rd" : "th"; f.shade(0, 700, .75, 0); f.text(`${n}${th}`, W / 2, 500, { size: 220, color: n === PLACE ? C.orange : C.white, scale: n === PLACE ? 1 + .15 * (1 - seg(t, T("twist", "161") + .2, T("twist", "161") + .5)) : 1 }); f.text("for tackles and interceptions", W / 2, 580, { size: 52 }); }
    if (t > rd && t < ps) f.title([["He just gets"], ["there first", C.orange]], 370, seg(t, T("read", "gets") - .1, T("read", "gets") + .3), { size: 112 });
    if (t > ps && t < mn) { const k = ease(seg(t, T("pass", "360") - .3, T("pass", "360") + 1)), q = T("pass", "Joshua"), a = seg(t, q - .1, q + .25); f.shade(0, 760, .7, 0); f.text("PEDRI", lerp(W / 2, 300, a), 340, { size: 60, color: C.peach }); f.text(String(Math.round(360 * k)), lerp(W / 2, 300, a), 510, { size: 190, color: C.orange }); f.text("KIMMICH", 780, 340, { size: 60, alpha: a, color: "#DCE4FF" }); f.text(String(Math.round(362 * out(seg(t, q, q + .7)))), 780, 510, { size: 190, alpha: a }); f.text("passes that moved the team up the pitch", W / 2, 590, { size: 44, weight: 500 }); }
    if (t > ak && t < end) f.title([["Who else"], ["does both?", C.orange]], 370, seg(t, ak, ak + .4), { size: 120 });
    if (t < end + .1) f.captions(t); f.label(); f.flash(t, top + .05, "255,150,70"); for (const x of [tr, tw, rd, ps, mn, ak]) f.flash(t, x, "120,150,255", .35, .2); f.endCard(t, end + .1, "Compare any two players");
  }
  return { scene: s, cam, update, flat, cover: 1.0, sfx: [[0, "whoosh"], ...fan.map((_, i) => [T("hook", "passing") - .75 + i * .07, "pop", i]), [miss, "down"], [tr, "whoosh"], [T("names", "Caicedo"), "tick"], [T("names", "Bruno"), "tick"], [top, "boom"], [tw, "whoosh"], ...[...Array(16)].map((_, i) => [tw + .5 + i * (T("twist", "161") - tw - .5) / 16, "tick"]), [T("twist", "161") + .15, "boom"], ...[0, 1, 2].map((i) => [race0 + .1 + (i + .6) * each, "kick"]), [ps, "whoosh"], ...ups.map((_, i) => [ps + .45 + i * (mn - ps - .6) / 12, "pop", i + 4]), [mn, "whoosh"], [T("mean", "destroyer"), "thud"], [T("mean", "10"), "thud"], [T("mean", "two"), "boom"], [ak, "whoosh"], [end + .1, "sting"]] };
}
