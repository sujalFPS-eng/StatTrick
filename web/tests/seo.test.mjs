import test from "node:test";
import assert from "node:assert/strict";
import { GAMES, PLACES, pageInfo } from "../src/lib/nav.ts";
import { head, pages, policy, robots, sitemap, siteUrl } from "../seo.ts";

const names = { players: ["Kylian Mbappé", "Evan N'Dicka"], clubs: ["Brighton & Hove Albion"] }, site = "https://example.com";

test("every page has its own title and description, short enough to be shown whole", () => {
  const all = [...Object.values(PLACES), ...Object.values(GAMES)].map((p) => pageInfo(p.to)).concat(pageInfo("/"));
  for (const k of ["title", "about"]) assert.equal(new Set(all.map((p) => p[k])).size, all.length, k);
  for (const p of all) assert.ok(p.title.length <= 62 && p.about.length < 160, p.path);
});
test("one address per page, however it is typed", () => {
  for (const at of ["/player/Kylian%20Mbapp%C3%A9", "/player/Kylian Mbappé/"]) assert.equal(pageInfo(at).path, "/player/Kylian%20Mbapp%C3%A9");
  assert.equal(pageInfo("/compare/").path, "/compare");
});
test("wrong addresses and the private shortlist stay out of search", () => {
  for (const at of ["/nothing", "/player/%E0%A4%A", "/player/a/b", "/shortlist"]) assert.equal(pageInfo(at).hidden, true, at);
  assert.ok(!pageInfo("/player/Kylian%20Mbapp%C3%A9").hidden);
});
test("the site map lists pages, clubs and players", () => {
  const map = sitemap(pages(names), site);
  for (const at of ["/", "/compare", "/play/curler", "/player/Kylian%20Mbapp%C3%A9", "/team/Brighton%20%26%20Hove%20Albion"]) assert.ok(map.includes(`<loc>${site}${at}</loc>`), at);
  for (const at of ["/shortlist", "/team"]) assert.ok(!map.includes(`<loc>${site}${at}</loc>`), at);
});
test("names can't break the page", () => assert.match(head(pageInfo("/team/Brighton%20%26%20%3Cb%3E"), site), /<title>Brighton &amp; &lt;b&gt;: squad/));
test("the shared fallback names no address of its own", () => assert.doesNotMatch(head(pageInfo("/"), site, false), /canonical|og:url|ld\+json/));
test("the address comes from SITE_URL, then Vercel, and may be missing", () => {
  assert.equal(siteUrl({ SITE_URL: "example.com/", VERCEL_PROJECT_PRODUCTION_URL: "x.vercel.app" }), site);
  assert.equal(siteUrl({ VERCEL_PROJECT_PRODUCTION_URL: "x.vercel.app" }), "https://x.vercel.app");
  assert.equal(siteUrl({}), "");
  assert.doesNotMatch(robots(""), /Sitemap/);
  assert.doesNotMatch(head(pageInfo("/compare"), ""), /canonical|og:image/);
});
test("pages may only talk to the API they were built for", () => {
  assert.match(policy("https://api.example.com/"), /script-src 'self';.*connect-src 'self' https:\/\/api\.example\.com;/);
  assert.throws(() => policy("stattrick-api.onrender.com"), /full address/);
});
test("a player's link shows that player's picture, every other link the general one", () => {
  assert.match(head(pageInfo("/player/Kylian%20Mbapp%C3%A9"), site), /og:image" content="https:\/\/example\.com\/api\/preview\?player=Kylian%20Mbapp%C3%A9"/);
  assert.match(head(pageInfo("/team/Arsenal"), site), /og:image" content="https:\/\/example\.com\/link-preview\.png"/);
});
