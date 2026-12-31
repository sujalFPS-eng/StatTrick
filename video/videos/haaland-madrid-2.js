/* If Haaland joins Real Madrid, who has to go? League numbers of 2026/27 up to 20 December, Transfermarkt's prices, reports read on 31 December 2026. */
import { four } from "../lib/four.js";
import { seg, back, C, W } from "../lib/stage.js";
import { balls, bars, card, jersey, KIT, RED, GREEN, GOLD, PALE } from "../lib/parts.js";
export const make = (T) => four(T, {
  club: "Real Madrid", kit: KIT.madrid, men: [{ id: "vin", name: "Vinícius", no: "7" }, { id: "mba", name: "Mbappé", no: "10" }, { id: "bel", name: "Bellingham", no: "5" }, { id: "gul", name: "Güler", no: "15" }],
  board: { gk: [34, 2, "1", ""], rb: [58, 13, "", ""], cb1: [43, 9, "", ""], cb2: [25, 9, "24", ""], lb: [10, 13, "", ""], m1: [42, 22, "14", ""], m2: [26, 22, "8", ""], gul: [58, 37, "15", ""], bel: [36, 28, "5", ""], vin: [10, 37, "7", ""], mba: [34, 45, "10", ""] },
  trouble: "mba", striker: "mba", loser: "vin", safe: ["bel", "gul"], safeWord: ["safe", "safe"], fourWord: "4", hitWord: "Kylian", goneWord: "Vinícius",
  open: (t, now, hit) => [now === "hook" ? [["Haaland or"], ["1 of these 4", C.orange]] : t < hit ? [["The biggest"], ["name first", C.orange]] : [["17 goals,"], ["same position", RED]], 350],
  wait: { safe1: ["5", "bel"], safe2: ["67", "gul"], caseb: ["plays", "vin"], casea: ["16", "mba"], catch: ["220", "", "vin"] },
  title: (t, now, s, gone) => ({ safe1: [["Bellingham"], ["is safe", GREEN]], safe2: [["Güler"], ["is safe", GREEN]], duel: [["2 players,"], ["1 place", C.orange]], caseb: [["Why Vinícius"], ["could stay", C.orange]], casea: [["Why Mbappé"], ["could stay", C.orange]], catch: [["Then there’s"], ["the money", GOLD]], real: [["Is any of"], ["this real?", C.orange]], answer: t < gone ? [["So who"], ["has to go?", C.orange]] : [["Vinícius"], ["has to go", RED]], cta: [["Sell Vinícius"], ["for Haaland?", C.orange]] })[now],
  show(f, t, now, a, at) {
    if (now === "safe1") { bars(f, t, [["Bellingham", 5, "5.0", GREEN, at("safe1", "5")], ["Mbappé + Haaland", 3.2, "3.2", RED, at("safe1", "Mbappé")]], 920, 215); f.text("Balls won back per 90 minutes, league", W / 2, 1345, { size: 36, weight: 500, color: PALE }); }
    if (now === "safe2") card(f, t, at("safe2", "67"), 920, "Chances made in La Liga: the most", "67", GREEN, 300);
    if (now === "caseb") { card(f, t, at("caseb", "plays"), 850, "On the left wing", "10 of 11 starts", GOLD, 240); card(f, t, at("caseb", "contract"), 1120, "New contract, signed in August", "Until 2032", GOLD, 240); }
    if (now === "casea") { balls(f, t, [["On the left", 20, "20", GOLD, at("casea", "20")]], 1000, "League goals from the left since 2022"); f.pill("16 starts there", W / 2, 910, { size: 50, k: seg(t, at("casea", "16"), at("casea", "16") + .3) }); }
    if (now === "catch") { bars(f, t, [["Haaland", 220, "€220M", C.orange, at("catch", "220")], ["Vinícius", 130, "€130M", "#F5F6FA", at("catch", "130", .6)]], 920, 215); f.text("Transfermarkt value", W / 2, 1345, { size: 36, weight: 500, color: PALE }); }
    if (now === "real") { const b = at("real", "Spanish"); if (t < b) jersey(f.g, W / 2, 1110, 420 * back(seg(t, a, a + .3)), KIT.madrid, "?"); card(f, t, b, 900, "Reported by SPORT, December", "Haaland + Mbappé?", GOLD, 240); const n = at("real", "almost"); card(f, t, n, 1160, "Madrid’s view", "Almost can’t work", RED, 220); }
    if (now === "cta") { jersey(f.g, 330, 1100, 330 * back(seg(t, a, a + .3)), ["#4B557A"], "7"); jersey(f.g, 750, 1100, 400 * back(seg(t, a + .15, a + .45)), KIT.madrid, "9"); }
  },
  sounds: (at) => [[at("safe1", "5"), "tick"], [at("safe1", "Mbappé"), "tick"], [at("safe2", "67"), "thud"], [at("caseb", "plays"), "tick"], [at("caseb", "contract"), "tick"], [at("casea", "16"), "tick"], [at("casea", "20"), "thud"], [at("catch", "220"), "thud"], [at("catch", "130", .6), "tick"], [at("real", "Spanish"), "tick"], [at("real", "almost"), "thud"]],
});
