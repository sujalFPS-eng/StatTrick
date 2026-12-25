import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";

// count.ts reads the API's address from the build, so only its two pure functions are run here
const src = readFileSync(new URL("../src/lib/count.ts", import.meta.url), "utf8").replace(/^import .*$/gm, "").replace(/declare global .*$/m, "");
const { cameFrom, plainAddress } = await import(`data:text/javascript,${encodeURIComponent(stripTypeScriptTypes(src))}`);

test("a visit is counted under the site or app it came from", () => {
  for (const [from, agent, to] of [["https://l.instagram.com/?u=x", "", "instagram"], ["", "Mozilla Instagram 300", "instagram"], ["https://t.co/abc", "", "x"], ["https://www.google.co.uk/", "", "google"],
    ["android-app://com.google.android.youtube", "", "youtube"], ["https://notreddit.com/", "", "other"], ["https://phoenix.com/", "", "other"], ["", "", "direct"]]) assert.equal(cameFrom(from, agent), to, from || agent);
});
test("nothing private is in the address Vercel gets", () => {
  assert.equal(plainAddress("https://a.app/play/google?code=secret"), "https://a.app/play/google");
  assert.equal(plainAddress("https://a.app/play/1v1/abc123#x"), "https://a.app/play/1v1");
  assert.equal(plainAddress("https://a.app/player/Pedri?tab=stats"), "https://a.app/player/Pedri");
});
