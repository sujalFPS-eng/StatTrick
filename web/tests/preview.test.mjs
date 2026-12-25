import test from "node:test";
import assert from "node:assert/strict";
import { facts, GET } from "../api/preview.js";

const pedri = { profile: { player: "Pedri", squad: "Barcelona", pos_clean: "CM", actual_value_m: 88.2 }, this_season: { games: 17, goals: 1, assists: 4 } };
const ask = (player) => GET(new Request(`https://example.com/api/preview?player=${encodeURIComponent(player)}`));

test("the picture leads with this season", () => {
  assert.deepEqual(facts(pedri), [["17", "games"], ["1", "goal"], ["4", "assists"], ["€88M", "market price"]]);
  assert.deepEqual(facts({ profile: { pos_clean: "GK" }, this_season: { games: 9, clean_sheets: 3 } }), [["9", "games"], ["3", "clean sheets"]]);
  assert.deepEqual(facts({ profile: { pos_clean: "ST", actual_value_m: 0.6 }, this_season: null }), [["€600K", "market price"]]);
});
test("a player gets a PNG, anything else the general picture", async (t) => {
  process.env.VITE_API_URL = "https://api.example.com";
  t.mock.method(globalThis, "fetch", async (url) => (String(url).endsWith("/players/Pedri") ? Response.json(pedri) : new Response("{}", { status: 404 })));
  const r = await ask("Pedri"), png = Buffer.from(await r.arrayBuffer());
  assert.equal(r.status, 200);
  assert.deepEqual([...png.subarray(1, 4)], [...Buffer.from("PNG")]);
  for (const name of ["Nobody", ""]) assert.equal((await ask(name)).headers.get("location"), "https://example.com/link-preview.png");
});
