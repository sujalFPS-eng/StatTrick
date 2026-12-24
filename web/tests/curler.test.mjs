// The rules of the daily game. Run with: npm test
import assert from "node:assert/strict";
import test from "node:test";
import { closest, fold, letter, nextExtra, points, puzzleName, search, season, shareText, stats, streak, titleFor, total, trophyText } from "../src/lib/curler.ts";

const day = (i) => new Date(Date.UTC(2027, 0, 1 + i)).toISOString().slice(0, 10);
const played = (idx, marks = "g", daily = true) => Object.fromEntries(idx.map((i) => [day(i), { marks, daily }]));
const run = (n, from = 0) => Array.from({ length: n }, (_, i) => i + from);

test("points: more the earlier, none without a goal; a win by half-time, a draw after it", () => {
  assert.deepEqual(["g", "xxg", "xxsg", "xxxxxg", "xxxxxx", "ssssss"].map(points), [100, 60, 40, 10, 0, 0]);
  assert.deepEqual(["g", "xxxg", "xxxxxs"].map(letter), ["W", "D", "L"]);
});
test("streak: losing keeps it, today isn't missed yet, a gap ends it", () => {
  assert.equal(streak(played(run(3), "xxxxxx"), day(2)).now, 3);
  assert.equal(streak(played(run(3)), day(3)).now, 3);
  assert.deepEqual(streak(played(run(3)), day(4)), { now: 0, best: 3, subs: 0, covered: false });
  assert.equal(streak(played([0, 1, 5]), day(5)).now, 1);
  assert.equal(streak(played(run(3), "g", false), day(2)).now, 0);              // training doesn't count
});
test("substitutes: one per seven days, at most two, used by themselves", () => {
  assert.equal(streak(played(run(7)), day(6)).subs, 1);
  assert.deepEqual(streak(played(run(7)), day(8)), { now: 7, best: 7, subs: 0, covered: true });
  assert.equal(streak(played(run(7)), day(9)).now, 0);                          // two missed days, one sub
  assert.equal(streak(played(run(30)), day(29)).subs, 2);
  assert.equal(streak({ ...played(run(7)), ...played(run(3, 8)) }, day(10)).now, 10);
});
test("season: 38 games played, missed days cost nothing, then a new one", () => {
  const s = season(played(run(38).map((i) => i * 3)));
  assert.deepEqual([s.number, s.played, s.points, s.title], [1, 38, 3800, "Champions"]);
  assert.deepEqual([season(played(run(39))).number, season(played(run(39))).played], [2, 1]);
  assert.equal(season({}).played, 0);
  assert.equal(titleFor(899), "Relegation battle");
});
test("stats count the turn a player was found in", () => {
  assert.deepEqual(stats({ ...played([0], "g"), ...played([1], "xsg"), ...played([2], "xxxxxx"), ...played([3], "g", false) }), { played: 3, solved: 2, wins: 2, byTurn: [1, 0, 1, 0, 0, 0] });
});
test("share text has no name and always six marks", () => {
  assert.equal(shareText(12, "xsg", 6, "stattrick.app/play"), "Curler #12 ⚽ 45'\n✖ ⏭ ⚽ ▫ ▫ ▫\nStreak 6 · stattrick.app/play");
  assert.match(shareText(-13, "xxxxxx", 0, "a"), /^Curler Pre-season 1 full time, no goal\n(✖ ?){6}\na$/);
});
test("search ignores accents and word order", () => {
  const list = [[1, "Martin Ødegaard", "Arsenal", 1998], [2, "Son Heung-Min", null, 1992], [3, "N'Golo Kanté", null, 1991]], keys = list.map((c) => ` ${fold(c[1])}`);
  const hit = (q) => search(list, keys, q).map((c) => c[0]);
  assert.deepEqual([hit("odeg"), hit("heung min son"), hit("ngolo"), hit("egaard"), hit("x")], [[1], [2], [3], [], []]);
});
test("closest guess: most in common, latest on a tie", () => {
  const g = (id, o) => ({ correct: false, clue: null, answer: null, guess: { id, chips: { age: "older", position: false, country: false, club: false, ...o } } });
  assert.equal(closest([g(1, { club: true, position: true }), g(2, { club: true }), g(3, { country: true, position: true })]).id, 3);
  assert.equal(closest([]), null);
});
test("trophies read as a fan would say them", () => {
  assert.equal(trophyText([["Champions League", 2], ["La Liga", 1]], 4), "2 × Champions League, La Liga");
  assert.equal(trophyText([["A", 1], ["B", 1], ["C", 1]], 2), "A, B and 1 more");
});
test("extra puzzles: points count in the total, never in streak or season", () => {
  const results = { ...played([0], "g"), "x-00000001": { marks: "xg", daily: false } };
  assert.deepEqual([total(results), season(results).points, streak(results, day(0)).now], [180, 100, 1]);
  const keys = ["x-00000001", "x-00000002", "x-00000003"], s = { v: 1, results, games: { "x-00000002": {} } };
  assert.equal(nextExtra(keys, s), "x-00000002");                              // the one already begun
  assert.equal(nextExtra(keys, { ...s, games: {} }, () => 0.99), "x-00000003");
  assert.equal(nextExtra(keys.slice(0, 1), s), null);
  assert.equal(puzzleName(null), "Extra time");
});
