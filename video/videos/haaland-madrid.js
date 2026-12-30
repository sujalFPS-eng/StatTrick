/* If Real Madrid sign Haaland, who starts and who goes? League numbers of 2026/27 up to 20 December, Transfermarkt's prices, reports read on 30 December 2026. */
import { arena, camera, shirt, flare, fly, shake, seg, ease, out, back, lerp, C, W } from "../lib/stage.js";
import { kitOf } from "../lib/kits.js";
import { backdrop, balls, bars, card, football, jersey, squad, KIT, RED, GREEN, GOLD, PALE } from "../lib/parts.js";
export function make(T) {
  const s = arena({ pitch: false, fog: [60, 170] }), cam = camera(38), kit = kitOf("Real Madrid"); s.key.castShadow = false;
  const men = [["MBAPPÉ", "10", -2], ["HAALAND", "9", 0], ["VINÍCIUS", "7", 2]].map(([n, no, x]) => { const m = shirt(kit, n, no); m.userData.x = x; s.add(m); return m; }), halo = flare(17, C.orange, .5); s.add(halo);
  const [hook, need, clash, left, vini, yan, run, money, press, answer, cta] = ["hook", "need", "clash", "left", "vini", "yan", "run", "money", "press", "answer", "cta"].map((x) => T(x)), at = (b, w, d = .12) => T.or(b, w) - d;
  const who = at("hook", "who", .3), end = at("cta", "Compare", .05), gone = at("answer", "Vinícius", .1), flatNow = (t) => t >= need && t < answer;
  const stops = [[0, [0, 4.3, 12.5], [0, 4, 0]], [who, [0, 4.4, 21], [0, 4.1, 0]], [need, [0, 4.4, 20], [0, 4.1, 0]], [answer, [-.5, 4.3, 20.5], [0, 4.1, 0]], [end + 3, [.6, 4.5, 21.5], [0, 4, 0]]];
  function update(t) {
    const hide = flatNow(t); s.children.forEach((o) => { if (!o.isLight) o.visible = !hide; }); if (hide) return; fly(cam, t, stops); shake(cam, t, 0, .15, .4); shake(cam, t, who + .1, .25, .4); shake(cam, t, gone + .2, .25, .4);
    men.forEach((m, i) => { const k = i === 1 || t >= answer ? 1 : back(seg(t, who + (i ? .15 : 0), who + .45 + (i ? .15 : 0))), off = i === 2 ? ease(seg(t, gone, gone + .8)) : 0; m.visible = k > 0 && off < 1; const up = t < need ? ease(seg(t, who, who + .5)) : 1; m.position.set(m.userData.x + off * 12, (i === 1 ? lerp(3.7, 5.3, up) : 2) + Math.sin(t * 1.7 + i) * .06, i === 1 ? .6 : 0); m.scale.setScalar((i === 1 ? lerp(1.6, 1.4, up) : 1.25) * Math.max(k, .001)); m.rotation.y = Math.sin(t * .9 + i) * .18 + off * 2; m.rotation.z = -off * .6; }); halo.position.set(0, 4, -3); s.focus(0, 4, 0);
  }
  const XI = { gk: [34, 2, "1", ""], rb: [58, 13, "", ""], cb1: [43, 9, "", ""], cb2: [25, 9, "24", ""], lb: [10, 13, "", ""], m1: [42, 22, "14", ""], m2: [26, 22, "8", ""], gul: [58, 37, "15", ""], bel: [34, 32, "5", ""], vin: [10, 37, "7", ""], mba: [34, 45, "10", ""] };
  function plan(f, t) {
    const go = at("left", "left", .5), v = at("vini", "Vinícius", 0), bench = at("vini", "bench", .5), y = at("yan", "Diomande", .3), k = ease(seg(t, go, go + .9)), off = ease(seg(t, bench, bench + .7));
    f.title(t < left ? [["Two strikers,"], ["one position", RED]] : t < vini ? [["Mbappé moves"], ["to the left", C.orange]] : t < yan ? [["So who"], ["sits down?", C.orange]] : [["Diomande"], ["waits too", C.orange]], 368, 1, { size: 104 });
    const shift = ease(seg(t, vini, vini + .5)) * (1 - off), home = [lerp(34, 11, k) + shift * 7, lerp(45, 39, k) - shift * 6];
    const b = squad(f, t, clash, XI, KIT.madrid, (id) => id === "mba" ? { p: home, name: "Mbappé", ring: GOLD, k: seg(t, clash, clash + .3) } : id === "vin" ? { k: t < v ? .55 * (1 - .4 * k) : 1, p: [10 - 9 * shift - off * 21, 37 + off * 7], name: t < v ? "" : "Vinícius", color: off > .5 ? "#4B557A" : KIT.madrid[0], ink: off > .5 ? "#C3CADB" : KIT.madrid[2], ring: t > v ? RED : undefined } : id === "gul" ? { name: "Güler" } : id === "bel" && t < left ? { name: "Bellingham" } : {}, { top: 560, bottom: 1340 });
    if (t > go && k < 1) b.arrow([[33, 45], [22, 48], [11, 40]], ease(seg(t, go - .1, go + .6)), { color: GOLD });
    const h = at("clash", "Haaland", .2), hk = seg(t, h, h + .3), side = t < left ? 1 : 1 - k; b.man([34 + 9 * side, 45.5], { color: C.orange, ink: C.night, label: "9", name: "Haaland", size: 52, glow: 1, k: hk });
    if (t > y) b.man([-5, 29], { color: "#4B557A", ink: "#C3CADB", label: "", name: "Diomande", size: 46, k: seg(t, y, y + .3) });
    const p = (word, value, a, color) => { const q = back(seg(t, a, a + .3)); if (q > 0) f.pill(value, W / 2, 1405, { size: 50, bg: color, color: C.night, k: seg(t, a, a + .3) }); };
    if (t >= left && t < vini) p("", "On the left: 16 starts, 20 goals", at("left", "16"), GOLD); if (t >= vini && t < yan) p("", "3 league goals", at("vini", "3"), "#FF8A90"); if (t >= yan) p("", "Also 3 league goals", at("yan", "3"), "#FF8A90");
  }
  function flat(f, t) {
    const g = f.g; if (flatNow(t)) backdrop(g, t); else { f.shade(0, 720, .92, 0); f.shade(1200, 1920, 0, .85); }
    if (t < need) f.title(t < who ? [["Haaland to"], ["Real Madrid?", C.orange]] : [["Who has"], ["to go?", RED]], 380, t < who ? seg(t, -.4, .1) : seg(t, who, who + .3), { size: 128 });
    else if (t < clash) { f.title([["League goals"], ["for Madrid", C.orange]], 375, seg(t, need, need + .3), { size: 112 }); balls(f, t, [["Mbappé", 17, "17", GOLD, at("need", "17")], ["The next best", 6, "6", RED, at("need", "nobody")]], 600, "This season"); }
    else if (t < run) plan(f, t);
    else if (t < money) { f.title([["Winning the"], ["ball back", C.orange]], 375, seg(t, run, run + .3), { size: 116 }); if (t < at("run", "Mbappé")) football(g, W / 2, 950, 210, back(seg(t, run + .1, run + .4))); bars(f, t, [["Mbappé + Haaland", 3.3, "3.3", RED, at("run", "Mbappé")], ["Bellingham, alone", 5, "5.0", GREEN, at("run", "Bellingham")]], 700); f.text("Per 90 minutes, league", W / 2, 1290, { size: 38, weight: 500, color: PALE }); }
    else if (t < press) { const a = at("money", "220"), b = at("money", "130"), y = at("money", "signed"); f.title([["The money"]], 400, seg(t, money, money + .3), { size: 128 }); if (t < a) return void (jersey(g, W / 2, 900, 520, ["#28345E"], "€"), f.label(), f.captions(t, 1530)); bars(f, t, [["Haaland", 220, "€220M", C.orange, a], ["Vinícius", 130, "€130M", "#F5F6FA", b]], 580); f.text("Transfermarkt value", W / 2, 1085, { size: 38, weight: 500, color: PALE }); card(f, t, y, 1130, "Vinícius’s contract", "Signed until 2032", GOLD, 240); }
    else if (t < answer) { f.title([["Is it"], ["real?", C.orange]], 380, seg(t, press, press + .3), { size: 128 }); const a = at("press", "One"), b = at("press", "Marca"); if (t < a) jersey(g, W / 2, 960, 520, KIT.madrid, "?"); card(f, t, a, 600, "One Spanish report", "Madrid get first refusal", GREEN, 290); card(f, t, b, 950, "Marca", "Not planning it", RED, 290); }
    else if (t < cta) f.title(t < gone ? [["Mbappé left,"], ["Haaland up front", C.orange]] : [["Vinícius"], ["has to go", RED]], 390, t < gone ? seg(t, answer, answer + .3) : seg(t, gone, gone + .3), { size: 112 });
    else if (t < end) f.title([["Vinícius"], ["for Haaland?", C.orange]], 390, seg(t, cta, cta + .3), { size: 124 });
    f.label(); if (t < end) f.captions(t, 1530); f.flash(t, who + .1, "255,170,90", .4, .3); f.flash(t, gone, "255,74,82", .4, .3); f.endCard(t, end, "Compare any 2 players");
  }
  return { scene: s, cam, update, flat, cover: hook + 1, sfx: [[0, "boom"], [who, "boom"], [need, "whoosh"], [at("need", "17"), "thud"], [at("need", "nobody"), "thud"], [clash, "whoosh"], [at("clash", "Haaland", .2), "boom"], [at("left", "left", .5), "whoosh"], [at("left", "16"), "rise"], [vini, "whoosh"], [at("vini", "3"), "tick"], [at("vini", "bench", .5), "whoosh"], [at("yan", "Diomande", .3), "tick"], [run, "whoosh"], [at("run", "Mbappé"), "tick"], [at("run", "Bellingham"), "thud"], [money, "whoosh"], [at("money", "220"), "boom"], [at("money", "130"), "thud"], [press, "whoosh"], [at("press", "One"), "thud"], [at("press", "Marca"), "thud"], [answer, "whoosh"], [gone, "boom"], [cta, "whoosh"], [end, "sting"]] };
}
