// 1v1 matches: the words around a result, whose turn it is and the page a link opens. Run with: npm test
import assert from "node:assert/strict";
import test from "node:test";
import { dareText, LENGTHS, outcome, resultText, RULES, yourTurn } from "../src/lib/match.ts";
import { CHALLENGE, GAMES, pageInfo } from "../src/lib/nav.ts";

test("who won, in words to send", () => {
  assert.deepEqual([outcome(3, 1), outcome(2, 2), outcome(0, 5)], ["W", "D", "L"]);
  assert.equal(resultText("Curler", 1240, "Alex", 980, "stattrick.example/play/1v1"), "Curler 1v1: 1,240–980 against Alex 🏆\nstattrick.example/play/1v1");
  assert.match(dareText("Curler", 1240), /1,240/);
  assert.doesNotMatch(dareText("Curler", null), /null|points/);
});
test("your turn: only when someone is there to answer", () => {
  assert.deepEqual([[null, "Sam"], [100, "Sam"], [null, null]].map(([mine, rival]) => yourTurn({ mine, rival })), [true, false, false]);
});
test("every game has rules, and a match link its own preview but no place in search", () => {
  assert.deepEqual(Object.keys(RULES).sort(), Object.keys(GAMES).sort());
  assert.deepEqual(LENGTHS.map((n) => RULES.curler(n).split(" ")[0]), ["Three", "Five", "Ten"]);
  const p = pageInfo("/play/1v1/ABCD2345");
  assert.equal(p.title, CHALLENGE.title);
  assert.ok(p.hidden && !pageInfo("/play/1v1").hidden && CHALLENGE.about.length < 160);
});
