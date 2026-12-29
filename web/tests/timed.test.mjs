// Requests that give up instead of loading for ever. Run with: npm test
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { after, before, test } from "node:test";
import { fetchFor } from "../src/lib/timed.ts";

let server, at;
before(() => new Promise((ok) => {
  server = createServer((q, r) => {
    if (q.url === "/never") return;
    r.writeHead(q.url === "/missing" ? 404 : 200, { "Content-Type": "application/json" });
    if (q.url === "/half") { r.write('{"a":'); return; }
    r.end('{"a":1}');
  }).listen(0, "127.0.0.1", () => { at = `http://127.0.0.1:${server.address().port}`; ok(); });
}));
after(() => { server.closeAllConnections(); server.close(); });

test("an answer comes through with its status and type", async () => {
  const r = await fetchFor(2000, `${at}/`);
  assert.deepEqual([r.ok, r.headers.get("content-type"), await r.json()], [true, "application/json", { a: 1 }]);
  assert.equal((await fetchFor(2000, `${at}/missing`)).status, 404);
});
test("no answer, or half of one, ends in an error the page can show", async () => {
  await assert.rejects(fetchFor(80, `${at}/never`), /Network timeout/);
  await assert.rejects(fetchFor(80, `${at}/half`), /Network timeout/);
});
test("leaving the page still cancels the request", async () => {
  const c = new AbortController(), r = fetchFor(5000, `${at}/never`, { signal: c.signal });
  c.abort();
  await assert.rejects(r, { name: "AbortError" });
});
