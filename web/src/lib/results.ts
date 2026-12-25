/** The models' own test results, read from what the pipeline and the validation scripts write (/methodology).
 *  Nothing here is typed in by hand: after a new test the pages show the new numbers. A test that is missing is left out. */
export interface Tests {
  model_metrics: { players?: number; oof_mae_eur_m?: number; oof_r2_log?: number };
  clone_validation?: { players?: number; variants?: Record<string, { players: number; top10: number }> };
  fit_validation?: { results?: Record<string, { moves: number; beats: number }> };
}
export interface Result { key: "price" | "style" | "fit"; name: string; figure: string; means: string; how: string }

const pc = (v: number) => `${Math.round(v * 100)}%`, many = (n: number) => n.toLocaleString("en-GB");

export function testResults(d: Tests): Result[] {
  const m = d.model_metrics, style = d.clone_validation?.variants?.["current settings"], fit = d.fit_validation?.results?.["new score"], out: Result[] = [];
  if (m.oof_mae_eur_m && m.players) out.push({ key: "price", name: "Price estimates", figure: `€${m.oof_mae_eur_m.toFixed(1)}M`, means: "average miss",
    how: `Each of ${many(m.players)} players is priced by models that never saw their own market price, then compared with it.${m.oof_r2_log ? ` The estimates explain ${pc(m.oof_r2_log)} of the differences between players' prices.` : ""}` });
  if (style?.players) out.push({ key: "style", name: "Similar players", figure: pc(style.top10), means: `found in the first 10. Luck gives ${pc(10 / style.players)}`,
    how: `I hid the names of ${many(style.players)} players and searched for each one using only their numbers from one season.` });
  if (fit?.moves) out.push({ key: "fit", name: "Club fit", figure: pc(fit.beats), means: "of other clubs ranked lower. Guessing gives 50%",
    how: `For ${many(fit.moves)} transfers the model hadn't seen, I checked how high it ranked the club the player really joined.` });
  return out;
}
