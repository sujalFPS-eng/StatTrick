// The rules of Higher or Lower, Back Four and Clean Sheet. Run with: npm test
import assert from "node:assert/strict";
import test from "node:test";
import { earlier, finish, fourOver, judge, nextGame, NO_PLAYS, playTotal, points, right, sameFour, shareText } from "../src/lib/games.ts";

test("points: the same as api/daily.py", () => {
  assert.deepEqual(["gggggggggg", "gxgxgxgxgx", "xxxxxxxxxx"].map((m) => points("duel", m)), [100, 50, 0]);
  assert.deepEqual(["gggg", "xgggg", "gxgxgg", "xxxgggg", "ggxxxx", "xxxx"].map((m) => points("four", m)), [100, 80, 60, 40, 20, 0]);
  assert.deepEqual(["ggggggggg", "ggggggggx", "xxxxxxxxx"].map((m) => points("sheet", m)), [100, 80, 0]);
});
test("higher or lower: the bigger number is right, but for age the earlier birthday", () => {
  const pair = (kind, a, b) => ({ kind, question: "", a: { value: a }, b: { value: b } });
  assert.equal(right(pair("value", 80, 20)), "a");
  assert.equal(right(pair("goals", 8, 20)), "b");
  assert.equal(right(pair("age", "1985-02-05", "1987-06-24")), "a");
});
test("back four: a group, one away, or neither; over at four groups or four mistakes", () => {
  const groups = [{ ids: [1, 2, 3, 4], also: [5, 6] }, { ids: [5, 6, 7, 8] }];
  assert.equal(judge(groups, [4, 3, 2, 1]).group, groups[0]);
  assert.deepEqual(judge(groups, [1, 2, 3, 5]), { group: null, oneAway: true, real: true });
  assert.deepEqual(judge(groups, [1, 2, 6, 5]), { group: null, oneAway: false, real: true });       // a true link: no mistake
  assert.deepEqual(judge(groups, [1, 2, 3, 7]), { group: null, oneAway: true, real: false });
  assert.ok(sameFour([1, 2, 3, 4], [4, 2, 3, 1]) && !sameFour([1, 2, 3, 4], [4, 2, 3, 5]));
  assert.deepEqual(["gggx", "ggxgg", "xxxx", "xgxgx"].map(fourOver), [false, true, true, false]);
});
test("results: the first one counts, and every game adds up", () => {
  const once = finish(NO_PLAYS, "four", "2027-01-02", "gggg", "2027-01-02"), twice = finish(once, "four", "2027-01-02", "xxxx", "2027-01-02");
  assert.equal(twice, once);
  const both = finish(once, "duel", "2027-01-01", "ggggggggxx", "2027-01-02");
  assert.deepEqual([both.results["four:2027-01-02"].daily, both.results["duel:2027-01-01"].daily, playTotal(both)], [true, false, 180]);
});
test("what's next: today's games in order, then earlier puzzles not played", () => {
  assert.equal(nextGame(new Set(["duel"]), "duel"), "four");
  assert.equal(nextGame(new Set(["sheet", "curler"]), "sheet"), "duel");
  assert.equal(nextGame(new Set(["curler", "duel", "four", "sheet"]), "four"), null);
  const p = finish(NO_PLAYS, "duel", "2027-01-02", "gggggggggg", "2027-01-03"), days = ["2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04"];
  assert.equal(earlier(days, p, "duel", "2027-01-03", "2027-01-03"), "2027-01-01");
  assert.equal(earlier(days, p, "duel", "2027-01-03", "2027-01-01"), null);
});
test("the share text gives nothing away and ends with the link", () => {
  assert.equal(shareText("Clean Sheet", "sheet", 3, "gxggggxgg", "x.app/play/clean-sheet"), "Clean Sheet #3: 7 of 9\n⚽ ▫ ⚽\n⚽ ⚽ ⚽\n▫ ⚽ ⚽\nx.app/play/clean-sheet");
});
