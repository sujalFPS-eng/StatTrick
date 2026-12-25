import test from "node:test";
import assert from "node:assert/strict";
import { googleUrl, inAppBrowser, takeTrip } from "../src/lib/google.ts";

const trip = { state: "s", nonce: "n", verifier: "v", from: "/play?friend=ABC", way: "in" };
test("Google is asked for a code, and never sees the verifier", () => {
  const u = new URL(googleUrl("id", "https://example.com", trip, "hash")), q = Object.fromEntries(u.searchParams);
  assert.equal(u.origin, "https://accounts.google.com");
  assert.equal(q.redirect_uri, "https://example.com/play/google");
  assert.deepEqual([q.response_type, q.code_challenge, q.code_challenge_method, q.state, q.nonce, q.scope], ["code", "hash", "S256", "s", "n", "openid profile"]);
  assert.ok(!Object.values(q).includes("v"));
});
test("a return counts once, and only if it started in this tab", () => {
  const kept = new Map();
  globalThis.sessionStorage = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v), removeItem: (k) => kept.delete(k) };
  const start = (t) => sessionStorage.setItem("stattrick.google", JSON.stringify(t));
  start(trip);
  assert.deepEqual(takeTrip("s"), trip);
  assert.equal(takeTrip("s"), null);
  start(trip); assert.equal(takeTrip("other"), null);
  start({ ...trip, from: "//evil.example" }); assert.equal(takeTrip("s"), null);
});
test("browsers inside other apps are recognised, normal ones are not", () => {
  for (const a of ["Mozilla/5.0 (iPhone) AppleWebKit Mobile/15E148 Instagram 300.0", "Mozilla/5.0 (Linux; Android 14; Pixel 8; wv) Chrome/120 Mobile", "Mozilla/5.0 (iPhone) musical_ly_33 BytedanceWebview", "Mozilla/5.0 (iPhone) [FBAN/FBIOS;FBAV/440]"]) assert.ok(inAppBrowser(a), a);
  for (const a of ["Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1", "Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/131.0.0.0 Mobile Safari/537.36", "Mozilla/5.0 (Windows NT 10.0) Firefox/133.0"]) assert.ok(!inAppBrowser(a), a);
});
