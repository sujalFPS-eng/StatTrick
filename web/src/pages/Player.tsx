import { PlayerNews } from "./News";
import { useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { enc, getJson, url, useApi, type Clone, type Fit, type Meta, type PlayerDetail, type Row, type SearchHit, type ValueHistory } from "../lib/api";
import { eur, int, label, pct, POSITIONS, short, years } from "../lib/format";
import { useShortlist } from "../lib/shortlist";
import { BandBar, Radar, ValueLine } from "../components/charts";
import DataTable from "../components/DataTable";
import { ErrorBox, Loading } from "../components/Status";

/** /player with no name: open the same default as the Streamlit app. */
export function DefaultPlayer() {
  const [to, setTo] = useState<string | null>(null);
  useEffect(() => {
    getJson<SearchHit[]>(url("/players", { q: "Fermin Lopez", limit: 1 }))
      .then((h) => h[0] ?? getJson<SearchHit[]>(url("/players", { limit: 1 })).then((x) => x[0]))
      .then((h) => setTo(h ? h.player : ""))
      .catch(() => setTo(""));
  }, []);
  if (to == null) return <Loading what="Loading players" />;
  if (!to) return <ErrorBox error="no players found" />;
  return <Navigate to={`/player/${enc(to)}`} replace />;
}

export default function Player() {
  const { name = "" } = useParams();
  const detail = useApi<PlayerDetail>(url(`/players/${enc(name)}`));
  if (detail.loading) return <Loading what={`Loading ${name}`} />;
  if (detail.error || !detail.data) return <ErrorBox error={detail.error ?? "unknown error"} />;
  return <PlayerView key={name} d={detail.data} />;
}

function PlayerView({ d }: { d: PlayerDetail }) {
  const p = d.profile;
  const sl = useShortlist();
  const [first, ...rest] = p.player.split(" ");
  const surplus = p.surplus_value_m ?? 0;
  const band = p.outside_band === 1 ? ["Priced below fair band", ""] : p.outside_band === -1 ? ["Priced above fair band", "orange"] : ["Fair price · inside band", ""];
  const tiles = d.radar.filter((r) => r.percentile != null).slice(0, 6);

  return (
    <>
      {d.current_season && !p.active_now && (
        <div className="notice">No top-five-league minutes in {d.current_season}. Last recorded season {p.last_season} at {p.squad}; club, value and contract may be out of date.</div>
      )}
      <div className="row">
        <section className="card hero" style={{ flex: "2 1 560px" }}>
          <svg viewBox="0 0 200 200" aria-hidden="true" style={{ position: "absolute", right: -40, bottom: -60, width: 320, opacity: 0.14 }}>
            <circle cx="100" cy="100" r="90" fill="none" stroke="#fff" strokeWidth="6" /><line x1="100" y1="10" x2="100" y2="190" stroke="#fff" strokeWidth="6" /><circle cx="100" cy="100" r="28" fill="none" stroke="#fff" strokeWidth="6" />
          </svg>
          <div className="chips">
            <span className="chip">{POSITIONS[p.pos_clean] ?? p.pos_clean}</span>
            <Link className="chip" to={`/team/${enc(p.squad)}`}>{p.squad}</Link>
            <span className="chip">{p.league}</span>
          </div>
          <h1 style={{ fontSize: "clamp(44px, 7vw, 72px)", lineHeight: 0.95, letterSpacing: "-0.03em" }}>{first}<br />{rest.join(" ")}</h1>
          <div style={{ marginTop: "auto", display: "flex", flexWrap: "wrap", gap: 28, fontSize: 14, alignItems: "flex-end" }}>
            <div><div style={{ opacity: 0.8 }}>Age</div><div className="stat-num">{p.age_clean != null ? Math.floor(p.age_clean) : "—"}</div></div>
            <div><div style={{ opacity: 0.8 }}>Career minutes</div><div className="stat-num">{int(p.min)}</div></div>
            <div><div style={{ opacity: 0.8 }}>Contract</div><div className="stat-num">{years(p.contract_years_left)}</div></div>
            <div style={{ marginLeft: "auto", display: "flex", gap: 8, flexWrap: "wrap", position: "relative" }}>
              <button type="button" className="btn light" onClick={() => (sl.has(p.player) ? sl.remove([p.player]) : sl.add([p.player]))}>
                {sl.has(p.player) ? "✓ On shortlist" : "+ Shortlist"}
              </button>
              <Link className="btn light" to={`/replace?player=${enc(p.player)}`}>Find a cheaper copy</Link>
            </div>
          </div>
        </section>
        <section className="card" style={{ flex: "1 1 300px" }}>
          <h2 className="eyebrow">Price check</h2>
          <div className="big-num">{eur(p.predicted_value_m)}</div>
          <div className="muted">model value vs <strong style={{ color: "var(--ink)" }}>{eur(p.actual_value_m)}</strong> market</div>
          <span className={`chip ${band[1]}`} style={{ alignSelf: "flex-start", padding: "8px 14px", fontSize: 14 }}>{band[0]}</span>
          <div className="small muted">
            {surplus >= 0 ? "Model sees " : "Market pays "}<strong>{eur(Math.abs(surplus))}</strong>{surplus >= 0 ? " more than the price" : " more than the model"}
            {p.status_premium_m != null && <> · status and contract premium {eur(p.status_premium_m)}</>}
          </div>
          {p.pred_value_low_m != null && p.pred_value_high_m != null && p.actual_value_m != null && (
            <div style={{ marginTop: "auto" }}><BandBar low={p.pred_value_low_m} high={p.pred_value_high_m} market={p.actual_value_m} /></div>
          )}
        </section>
      </div>

      <div className="grid">
        <section className="card">
          <h2>Style</h2>
          <div className="tiles">
            {tiles.map((t) => (
              <div key={t.stat} className="tile">
                <div className={`v ${(t.percentile ?? 0) < 60 ? "low" : ""}`}>{t.percentile}</div>
                <div className="l">{short(t.stat)}</div>
              </div>
            ))}
          </div>
          <div className="small muted">Percentile among {(POSITIONS[p.pos_clean] ?? p.pos_clean).toLowerCase()}s, per 90 minutes</div>
        </section>
        <ForecastCard p={p} />
        <FitCard player={p.player} home={p.squad} />
      </div>

      <ValueCard player={p.player} p={p} />
      <Clones player={p.player} />
      <FormCard player={p.player} />
      <StatsCard d={d} />
      <PlayerNews player={p.player} />
    </>
  );
}

function ForecastCard({ p }: { p: PlayerDetail["profile"] }) {
  const chg = p.forecast_change_pct;
  return (
    <section className="card">
      <h2>12-month outlook</h2>
      {p.forecast_value_m == null ? (
        <p className="muted">No market forecast for this player yet.</p>
      ) : (
        <>
          <div className="big-num" style={{ fontSize: 48 }}>{eur(p.forecast_value_m)}</div>
          <div className="muted">{pct(chg)} from {eur(p.forecast_base_value_m)}{p.forecast_base_date ? ` (valued ${p.forecast_base_date})` : ""}</div>
          <div className="small muted">Likely range {eur(p.forecast_low_m)} – {eur(p.forecast_high_m)}. Predicts Transfermarkt's next valuation from its history, age, club and output.</div>
        </>
      )}
    </section>
  );
}

function FitCard({ player, home }: { player: string; home: string }) {
  const meta = useApi<Meta>(url("/meta"));
  const clubs = meta.data?.profiled_clubs ?? [];
  const [club, setClub] = useState(home);
  const fit = useApi<Fit>(url(`/players/${enc(player)}/fit`, { club }));
  return (
    <section className="card night">
      <h2>Club fit</h2>
      <div className="big-num" style={{ fontSize: 72, color: "#FF9A4D" }}>{fit.data ? (fit.data.fit_score == null ? "—" : Math.round(fit.data.fit_score)) : "…"}</div>
      <div className="muted" style={{ lineHeight: 1.5 }}>
        {fit.data ? (fit.data.fit_score == null ? fit.data.tier : <>{fit.data.target_squad}'s {fit.data.position_group?.toLowerCase()} unit plays <strong style={{ color: "#fff" }}>{fit.data.archetype}</strong>. {fit.data.tier}.</>) : " "}
      </div>
      <label className="field" style={{ color: "#C3CADB", marginTop: "auto" }}>
        Try another club
        <select value={club} onChange={(e) => setClub(e.target.value)}>
          {(clubs.includes(home) ? clubs : [home, ...clubs]).map((c) => <option key={c}>{c}</option>)}
        </select>
      </label>
    </section>
  );
}

function ValueCard({ player, p }: { player: string; p: PlayerDetail["profile"] }) {
  const vh = useApi<ValueHistory>(url(`/players/${enc(player)}/value-history`));
  if (!vh.data || vh.data.points.length < 2) return null;
  const last = vh.data.points[vh.data.points.length - 1].date;
  const fdate = new Date(Date.parse(last) + 365 * 864e5).toISOString().slice(0, 10);
  return (
    <section className="card">
      <h2>Market value over time</h2>
      <ValueLine points={vh.data.points}
                 forecast={p.forecast_value_m != null ? { date: fdate, mid: p.forecast_value_m, low: p.forecast_low_m, high: p.forecast_high_m } : null} />
      <div className="small muted">Transfermarkt valuations. The orange point is the 12-month forecast, with its likely range.</div>
    </section>
  );
}

function Clones({ player }: { player: string }) {
  const [k, setK] = useState(5);
  const [samePos, setSamePos] = useState(false);
  const c = useApi<Clone[]>(url(`/players/${enc(player)}/clones`, { top_k: k, same_position: samePos }));
  return (
    <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="page-title" style={{ alignItems: "center" }}>
        <h2 style={{ fontSize: 26 }}>Plays like him</h2>
        <div style={{ display: "flex", gap: 14, flexWrap: "wrap", alignItems: "center" }}>
          <label className="check"><input type="checkbox" checked={samePos} onChange={(e) => setSamePos(e.target.checked)} />Same position only</label>
          <button type="button" className="btn ghost" onClick={() => setK(k === 5 ? 10 : 5)}>{k === 5 ? "Show 10" : "Show 5"}</button>
        </div>
      </div>
      {c.loading && <Loading what="Finding clones" />}
      {c.error && <ErrorBox error={c.error} />}
      {c.data && (
        <div className="clones">
          {c.data.map((x) => (
            <Link key={x.player} to={`/player/${enc(x.player)}`} className="clone"
                  title={x.alike.length ? `Alike in ${x.alike.map((a) => short(a.stat)).join(", ")}` : undefined}>
              <div className="top"><span>{x.squad} · {x.age_clean != null ? Math.floor(x.age_clean) : "—"}</span><span className="sim">{x.similarity?.toFixed(0)}%</span></div>
              <div className="name">{x.player}</div>
              <div className="small muted">{eur(x.actual_value_m)} · confidence {x.confidence ?? "—"}% · stability {x.stability ?? "—"}%</div>
              {x.alike.length > 0 && <div className="small muted">Alike: {x.alike.map((a) => short(a.stat)).join(", ")}</div>}
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

function FormCard({ player }: { player: string }) {
  const f = useApi<Row[]>(url(`/players/${enc(player)}/form`));
  if (!f.data || f.data.length === 0) return null;
  const rows = f.data.filter((r) => typeof r.min === "number" && (r.min as number) > 0).slice().reverse();
  if (!rows.length) return null;
  const cols = ["season", "squad", "min", "gls_per90", "ast_per90", "xg_per90", "xag_per90", "prgc_per90", "prgp_per90", "tkl_per90"];
  return (
    <section className="card">
      <h2>Season by season</h2>
      <DataTable rows={rows} cols={cols} headers={{ season: "Season" }} caption="Per-90 output by season" />
      <div className="small muted">A season with a mid-season move combines both clubs, weighted by minutes. Event stats (xG, progression) may be blank for recent seasons.</div>
    </section>
  );
}

function StatsCard({ d }: { d: PlayerDetail }) {
  const radar = d.radar.filter((r) => r.percentile != null);
  const rows = d.stats.filter((s) => s.value != null);
  return (
    <div className="grid">
      <section className="card">
        <h2>Profile</h2>
        <Radar axes={radar.map((r) => short(r.stat))} series={[{ name: d.profile.player, values: radar.map((r) => r.percentile as number) }]} />
      </section>
      <section className="card">
        <h2>Every stat</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">Stat</th><th className="num" scope="col">Per 90</th><th className="num" scope="col">Percentile</th></tr></thead>
            <tbody>{rows.map((s) => (
              <tr key={s.stat}><td>{label(s.stat)}</td><td className="num">{s.value?.toFixed(2)}</td><td className="num">{s.percentile ?? "—"}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
