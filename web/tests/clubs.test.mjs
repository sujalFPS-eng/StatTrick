import test from "node:test";
import assert from "node:assert/strict";
import { findClubs } from "../src/lib/clubs.ts";

const clubs = ["Atlético Madrid", "Inter", "Manchester City", "Manchester United", "Milan", "Paris FC", "Paris Saint-Germain", "Real Betis", "Real Madrid", "Tottenham"];
const aliases = { Inter: ["inter milan"], Milan: ["ac milan"], "Manchester United": ["man utd"], "Paris Saint-Germain": ["psg", "paris"], Tottenham: ["spurs", "tottenham hotspur"] };
const first = (q) => findClubs(clubs, aliases, q)[0];

test("clubs answer to the names people type", () => {
  for (const [q, club] of [["psg", "Paris Saint-Germain"], ["paris saint germain", "Paris Saint-Germain"], ["Man Utd", "Manchester United"], ["spurs", "Tottenham"], ["inter milan", "Inter"], ["atletico", "Atlético Madrid"], ["betis", "Real Betis"]]) assert.equal(first(q), club, q);
});
test("the club's own name comes before another club's nickname", () => assert.deepEqual(findClubs(clubs, aliases, "milan"), ["Milan", "Inter"]));
test("FC and the like are optional, but Paris FC is its own club", () => {
  for (const [q, club] of [["Tottenham FC", "Tottenham"], ["real madrid c.f.", "Real Madrid"], ["AC Inter", "Inter"], ["tottenham f", "Tottenham"], ["paris fc", "Paris FC"], ["paris", "Paris Saint-Germain"]]) assert.equal(first(q), club, q);
});
test("nothing for one letter or a player", () => { assert.deepEqual(findClubs(clubs, aliases, "m"), []); assert.deepEqual(findClubs(clubs, aliases, "haaland"), []); });
