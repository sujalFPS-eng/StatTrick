import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { testResults } from "../src/lib/results.ts";

const file = (n) => JSON.parse(readFileSync(new URL(`../../data/${n}.json`, import.meta.url), "utf8"));

test("the page about who built it reads all three results from the models' own files", () => {
  // a renamed key in a validation script would silently drop its result from the page
  const r = testResults({ model_metrics: file("model_metrics"), clone_validation: file("clone_validation"), fit_validation: file("fit_validation") });
  assert.deepEqual(r.map((x) => x.key), ["price", "style", "fit"]);
});
test("the numbers follow the files", () => {
  const [price, style, fit] = testResults({ model_metrics: { players: 2432, oof_mae_eur_m: 5.38, oof_r2_log: 0.822 }, clone_validation: { variants: { "current settings": { players: 557, top10: 0.3645 } } }, fit_validation: { results: { "new score": { moves: 1000, beats: 0.807 } } } });
  assert.equal(price.figure, "€5.4M");
  assert.match(price.how, /2,432 players.*82%/);
  assert.equal(`${style.figure} ${style.means}`, "36% found in the first 10. Luck gives 2%");
  assert.equal(fit.figure, "81%");
  assert.deepEqual(testResults({ model_metrics: {} }), []);
});
