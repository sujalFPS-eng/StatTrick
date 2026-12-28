import { url, useApi } from "../lib/api";
import { FORECASTS_ON } from "../lib/flags";
import { eur, monthYear, season } from "../lib/format";
import { AccuracyBars, FACTOR_LABELS, FactorBars } from "../components/charts";
import PageHeader, { Freshness } from "../components/PageHeader";
import Sections from "../components/Sections";
import { PlotCard } from "../components/pages/bits";
import { WordList } from "../components/Words";
import { TERMS } from "../lib/glossary";
import { ErrorBox, Skeleton } from "../components/Status";

interface Forecast { available?: boolean; within_10pct: number; within_25pct: number; within_50pct: number; no_change_within_25pct: number; direction_right?: number; backtest: string; backtest_players: number; mae_eur_m: number; mae_eur_m_if_no_change: number; forecast_for?: string }
interface Variant { players: number; top1: number; top5: number; top10: number }
interface M {
  model_metrics: Record<string, unknown> & { band_coverage_15_85?: number; forecast?: Forecast };
  feature_importance: { models?: Record<string, { factors: { name: string; perm_r2_drop: number }[] }> };
  fit_validation?: { results?: Record<string, { moves: number; beats: number }> };
  clone_validation: { holdout?: string; players?: number; variants?: Record<string, Variant> };
}
/** Readable names for the raw figures; anything not listed keeps its own name. */
const NAMES: Record<string, string> = {
  built_on: "Model built on", season_in_progress: "Season in progress", players: "Players", unmatched_players: "Players without a price match", oof_r2_eur: "Price differences explained, in euros (R²)", oof_r2_log: "Price differences explained, in percentages (R²)",
  market_profile_r2_log: "The same with club, caps and contract added (R²)", oof_mae_eur_m: "Average miss, €M", band_coverage_15_85: "Real prices inside the fair range", players_without_advanced_stats: "Players without detailed stats", players_without_price: "Players shown without an estimate, as they have no usable price", tm_club_mismatch: "Players whose club differs between sources",
  non_exact_tm_matches: "Prices matched on a similar name", xg_coverage_current_season: "Players with xG this season", smearing_factor: "Log-to-euro correction",
  within_10pct: "Forecasts within 10%", within_25pct: "Forecasts within 25%", within_50pct: "Forecasts within 50%", median_miss_pct: "Middle forecast miss, %", direction_right: "Rise or fall called right", no_change_within_25pct: "Within 25% if we'd guessed no change", trained_on_anchors: "Seasons trained on",
  backtest: "Forecast test", backtest_players: "Players in the forecast test", r2_of_change: "Price changes explained (R²)", mae_eur_m: "Average forecast miss, €M", mae_eur_m_if_no_change: "Average miss if we'd guessed no change, €M", median_actual_change_pct: "Middle price change that year, %",
  top_fifth_predicted_pct: "Top fifth: forecast change, %", top_fifth_actual_pct: "Top fifth: real change, %", top_fifth_share_rose: "Top fifth: share that rose", bottom_fifth_predicted_pct: "Bottom fifth: forecast change, %", bottom_fifth_actual_pct: "Bottom fifth: real change, %", value_as_of: "Prices as of", forecast_for: "Forecast for", players_forecast: "Players with a forecast",
};
const SHARE = /^(within|no_change|direction|band_coverage|xg_coverage|top_fifth_share)/;
const show = (k: string, v: unknown) => (typeof v === "number" ? (SHARE.test(k) ? `${Math.round(v * 100)}%` : Number.isInteger(v) ? v.toLocaleString("en-GB") : v.toFixed(2)) : Array.isArray(v) ? v.join(", ") : typeof v === "string" ? v : null);
const p100 = (v: number) => `${Math.round(v * 100)}%`;

export default function Methodology() {
  const res = useApi<M>(url("/methodology")), d = res.data;
  const fc = d?.model_metrics.forecast, f = FORECASTS_ON && fc?.available !== false ? fc : undefined, factors = d?.feature_importance.models?.A?.factors ?? [], variants = d?.clone_validation.variants ?? {}, fitTest = d?.fit_validation?.results?.["new score"], clones = variants["current settings"] ?? Object.values(variants)[0], cover = d?.model_metrics.band_coverage_15_85;
  const said = f && (f.within_25pct >= 0.495 && f.within_25pct < 0.55 ? "Half" : p100(f.within_25pct)), year = f?.backtest.match(/(\d{4})\s*$/)?.[1], luck = { value: 10 / (clones?.players || 1), label: "By luck" };
  const top = [...factors].sort((a, b) => b.perm_r2_drop - a.perm_r2_drop).slice(0, 2).map((x) => (FACTOR_LABELS[x.name] ?? x.name).toLowerCase());
  const all = d ? [...Object.entries(d.model_metrics), ...Object.entries(f ?? {})].filter(([k, v]) => k !== "forecast" && k !== "available" && show(k, v) !== null) : [];
  return (
    <>
      <PageHeader title="How it works" eyebrow="What the numbers mean and how far to trust them" actions={<Freshness />} finding={res.error ? undefined : !d ? null : f ? `${said} of our last test's forecasts landed within 25% of the real price.` : "Where every number comes from."} />
      {res.error && <ErrorBox error={res.error} retry={res.retry} />}
      {!d && !res.error && <Skeleton height={360} />}
      {d && (
        <>
          <Sections label="How it works" of={[
            { key: "ideas", name: "The three ideas", body: <section className="card">
            <h2>The three ideas behind StatTrick</h2>
            <div className="explain">
              <div><h3>Our price estimate</h3><p>We look at thousands of players and learn what age, minutes, performance, position and league usually cost. Four models do this together, and one is our own: it studied the prices of past seasons first, then today's. We price each player without looking at their own market price. That market price is the average of FotMob's and Transfermarkt's: on 468 transfers of 2026 the average came closer to the fee really paid than either site alone. The fair range is where about 7 in 10 real prices should land. Club, international caps and contract are worked out separately, as the extra for club and fame. Players need 1,500 league minutes, or 450 if they are playing this season. Those newcomers are marked, and their fair range is wider.</p></div>
              <div><h3>Playing style</h3><p>We taught the computer what stays the same about a player from one season to the next, so it knows which stats say most about each position. It looks at what a player does, where on the pitch they get the ball, and how often their dribbles, headers and crosses come off. Two players are alike when those match. A score of 0% is no closer than a typical player in that position, and 100% is the same numbers all round. Playing in another position counts against a match. Part of a player's numbers comes from how their team plays: a centre-back at a team that keeps the ball passes more. We take some of that out. Recent seasons count more, and with few minutes we treat a player as closer to average.</p></div>
              <div><h3>Club fit</h3><p>Each club's defence, midfield and attack gets a style from the players with 400 or more minutes. Club fit then ranks every club for a player by similar style, similar price level, and ties: knowing the league, having played there before, or teammates from the same country. A score of 80 means a better fit than 80 of 100 clubs. The weights were learned from real transfers{fitTest ? `, and checked on ${fitTest.moves.toLocaleString("en-GB")} later ones: the club a player really joined ranked above ${Math.round(100 * fitTest.beats)}% of the others, where guessing gives 50%` : ""}. It shows what clubs tend to do, not whether a move would work out.</p></div>
            </div>
          </section> },
            { key: "words", name: "Every word explained", ids: ["words"], body: <section className="card word-list" id="words">
            <h2>Every word explained</h2>
            <WordList of={Object.keys(TERMS)} />
          </section> },
            { key: "checks", name: "How good is it?", ids: ["forecasts", "factors", "range", "style"], body: <>
              <div className="fill-grid">
            {f && <PlotCard id="forecasts" title="How close were the price forecasts?" question={`We forecast ${f.backtest_players.toLocaleString("en-GB")} players a year ahead, then checked against ${year ?? "the real"} prices${f.direction_right ? `. Rise or fall was right ${p100(f.direction_right)} of the time` : ""}.`} hook={`We forecast ${f.backtest_players.toLocaleString("en-GB")} player prices a year ahead. ${said} landed within 25%`} from="StatTrick model against market prices" asOf={year ? `Tested on ${year} prices` : undefined} path="/methodology"
              draw={(p) => <AccuracyBars rows={[{ label: "Within 10% of the real price", value: f.within_10pct }, { label: "Within 25%", value: f.within_25pct, marker: { value: f.no_change_within_25pct, label: "If we'd guessed no change" } }, { label: "Within 50%", value: f.within_50pct }]} {...p} />}
              note={`The average miss was ${eur(f.mae_eur_m)}; guessing no change would have missed by ${eur(f.mae_eur_m_if_no_change)}.${f.forecast_for ? ` Today's forecasts are for ${monthYear(`${f.forecast_for}-01`)}.` : ""}`} />}
            {factors.length > 0 && <PlotCard id="factors" title="What drives a price?" question={`${top[0].replace(/^./, (c) => c.toUpperCase())} matters most, then ${top[1]}. The biggest is set to 100, and the rest are compared with it.`} hook={`What decides a footballer's price? ${top[0].replace(/^./, (c) => c.toUpperCase())} more than anything`} from="StatTrick estimates" path="/methodology"
              draw={(p) => <FactorBars factors={[...factors].sort((a, b) => b.perm_r2_drop - a.perm_r2_drop).map((x) => ({ name: x.name, label: FACTOR_LABELS[x.name] ?? x.name, value: Math.max(0, x.perm_r2_drop) }))} {...p} />} note="Measured by hiding each fact and seeing how much worse our estimates get." />}
            {cover !== undefined && <PlotCard id="range" title="Does the fair range hold?" question="We want 7 in 10 real prices to land inside it. A range wide enough to catch everything would tell you nothing." hook={`How often is our fair range right? ${Math.round(cover * 10)} times in 10`} from="StatTrick estimates against market prices" path="/methodology" draw={(p) => <AccuracyBars rows={[{ label: "Real prices inside the fair range", value: cover, marker: { value: 0.7, label: "What we aim for" } }]} {...p} />} />}
            {clones && <PlotCard id="style" title="Can it recognise a player by style alone?" question={`We hid the names of ${clones.players.toLocaleString("en-GB")} players and searched for each one using only their ${season(d.clone_validation.holdout)} stats. ${p100(clones.top1)} came up first.`} hook={`We hid ${clones.players.toLocaleString("en-GB")} players' names. For ${p100(clones.top10)}, style alone put the right one in the first 10 results`} from="StatTrick style matching" path="/methodology" draw={(p) => <AccuracyBars rows={[{ label: "First result is the same player", value: clones.top1 }, { label: "In the first 5", value: clones.top5 }, { label: "In the first 10", value: clones.top10, marker: luck }]} {...p} />} />}
          </div>
              <section className="card"><details><summary>All the technical figures</summary><div className="table-wrap figures" style={{ marginTop: 14 }}><table><tbody>{all.map(([k, v]) => <tr key={k}><td>{NAMES[k] ?? k.replace(/_/g, " ")}</td><td className="num">{show(k, v)}</td></tr>)}</tbody></table></div></details></section>
            </> },
          ]} />
        </>
      )}
    </>
  );
}
