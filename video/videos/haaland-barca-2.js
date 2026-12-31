/* If Haaland joins Barcelona, who sits down? League numbers of 2026/27 up to 29 December, Transfermarkt's price, reports read on 31 December 2026. */
import { four } from "../lib/four.js";
import { seg, back, C, W } from "../lib/stage.js";
import { balls, bars, card, jersey, KIT, RED, GREEN, GOLD, PALE } from "../lib/parts.js";
export const make = (T) => four(T, {
  club: "Barcelona", kit: KIT.barca, men: [{ id: "yam", name: "Yamal", no: "10" }, { id: "rap", name: "Raphinha", no: "11" }, { id: "fer", name: "Fermín", no: "16" }, { id: "gor", name: "Gordon", no: "17" }],
  board: { gk: [34, 2, "1", ""], rb: [58, 13, "2", ""], cb1: [43, 9, "5", ""], cb2: [25, 9, "4", ""], lb: [10, 13, "3", ""], m1: [42, 22, "6", ""], m2: [26, 22, "8", ""], yam: [58, 37, "10", ""], fer: [36, 28, "16", ""], gor: [10, 37, "17", ""], rap: [34, 45, "11", ""] },
  trouble: "rap", striker: "rap", loser: "gor", safe: ["yam", "fer"], safeWord: ["Yamal", "safe"], fourWord: "4", hitWord: "trouble", goneWord: "Gordon",
  open: (t, now, hit) => [now === "hook" ? [["Haaland joins."], ["Who sits down?", C.orange]] : t < hit + 1.4 ? [["Raphinha"], ["is in trouble", RED]] : [["24 goals,"], ["same position", RED]], 350],
  wait: { safe1: ["assists", "yam"], safe2: ["10", "fer"], caseb: ["played", "gor"], casea: ["35", "rap"], catch: ["26", "", "rap"], real: ["220", ""] },
  title: (t, now, s, gone) => ({ safe1: [["Yamal"], ["is safe", GREEN]], safe2: [["Fermín"], ["is safe", GREEN]], duel: [["2 players,"], ["1 place", C.orange]], caseb: [["Why Gordon"], ["could stay", C.orange]], casea: [["Why Raphinha"], ["could stay", C.orange]], catch: [["But there’s"], ["a catch", RED]], real: [["Could it"], ["even happen?", C.orange]], answer: t < gone ? [["So who"], ["sits down?", C.orange]] : [["Gordon goes"], ["to the bench", RED]], cta: [["Bench Gordon"], ["for Haaland?", C.orange]] })[now],
  show(f, t, now, a, at) {
    if (now === "safe1") { card(f, t, at("safe1", "assists"), 850, "Assists in La Liga: the most", "11", GREEN, 240); card(f, t, at("safe1", "dribbles"), 1120, "Dribbles in La Liga: the most", "63", GREEN, 240); }
    if (now === "safe2") balls(f, t, [["League goals", 10, "10", GREEN, at("safe2", "10")]], 900, "From midfield, this season");
    if (now === "caseb") { if (t < at("caseb", "wins")) { const q = at("caseb", "played"); f.text("13", W / 2, 1110, { size: 260, color: GOLD, scale: back(seg(t, q, q + .3)) }); f.text("starts on the left this season", W / 2, 1195, { size: 50, alpha: seg(t, q, q + .3) }); } else f.text("Balls won back per 90 minutes, league", W / 2, 1345, { size: 36, weight: 500, color: PALE }); bars(f, t, [["Gordon", 3.1, "3.1", GREEN, at("caseb", "wins")], ["Raphinha", 1.7, "1.7", GOLD, at("caseb", "twice")]], 920, 215); }
    if (now === "casea") { balls(f, t, [["On the left wing", 20, "20", GOLD, at("casea", "20")]], 1000, "League goals, 2024 to 2026"); f.pill("35 starts there in 2 seasons", W / 2, 910, { size: 50, k: seg(t, at("casea", "35"), at("casea", "35") + .3) }); }
    if (now === "catch") { bars(f, t, [["Haaland", 26, "26", KIT.city[0], at("catch", "26")], ["Raphinha", 47, "47", GOLD, at("catch", "47")]], 920, 215); f.text("Touches per 90 minutes, league", W / 2, 1345, { size: 36, weight: 500, color: PALE }); }
    if (now === "real") { card(f, t, at("real", "220"), 850, "Transfermarkt value", "€220M", GOLD, 240); card(f, t, at("real", "president"), 1120, "Barcelona’s president, 11 December", "Not this winter", RED, 240); }
    if (now === "cta") { jersey(f.g, 330, 1100, 330 * back(seg(t, a, a + .3)), ["#28345E"], "17"); jersey(f.g, 750, 1100, 400 * back(seg(t, a + .15, a + .45)), KIT.barca, "9"); }
  },
  sounds: (at) => [[at("safe1", "assists"), "tick"], [at("safe1", "dribbles"), "tick"], [at("safe2", "10"), "tick"], [at("caseb", "wins"), "tick"], [at("caseb", "twice"), "tick"], [at("casea", "35"), "tick"], [at("casea", "20"), "thud"], [at("catch", "26"), "tick"], [at("catch", "47"), "tick"], [at("real", "220"), "thud"], [at("real", "president"), "thud"]],
});
